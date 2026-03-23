async def _process_single_sample(
    session,
    run: Run,
    sample: Sample,
    adapter,
    cache_service: LLMCacheService,
    prompt_engine,
    system_prompt: str,
    user_prompt_template: str,
    task_logger,
) -> dict:
    """
    处理单个样本
    
    工作流程：
    1. 断点检查：如果已有成功结果，跳过
    2. 准备提示词
    3. 检查缓存
    4. 调用模型 API（缓存未命中时）
    5. 执行评测
    6. 保存结果
    """
    from sqlalchemy import select
    from app.services.evaluator import run_evaluation
    from app.services.adapters import MediaInput
    
    sample_start_time = time.time()
    from_cache = False
    latency_ms = 0
    token_usage = {}
    
    async with AsyncSessionLocal() as sample_session:
        try:
            result = await sample_session.execute(
                select(EvaluationResult).where(
                    EvaluationResult.run_id == run.id,
                    EvaluationResult.sample_id == sample.id,
                    EvaluationResult.status == SampleStatus.COMPLETED.value,
                )
            )
            existing = result.scalar_one_or_none()
            
            if existing:
                task_logger.info(f"Sample {sample.sample_id} already completed, skipping")
                return {
                    "sample_id": str(sample.id),
                    "success": True,
                    "cached": True,
                    "skipped": True,
                }
        except Exception as e:
            task_logger.error(f"Error checking existing result: {str(e)}")
        
        try:
            prepared_prompt = prompt_engine.prepare_prompt(
                sample=sample,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt_template,
            )
            
            prompt_hash = compute_prompt_hash(
                system_prompt=prepared_prompt.system_prompt,
                user_prompt=prepared_prompt.user_prompt,
            )
            
            media_paths = []
            if sample.video_path:
                media_paths.append(sample.video_path)
            if sample.image_path:
                media_paths.append(sample.image_path)
            
            input_hash = compute_input_hash(
                input_text=sample.input_text or "",
                media_paths=media_paths,
            )
            
            model_config = run.model_config or {}
            model_name = model_config.get("name", "gpt-4o")
            provider = model_config.get("provider", "openai")
            force_refresh = model_config.get("force_refresh", False)
            
            cached = await cache_service.get(
                model_name=model_name,
                prompt_hash=prompt_hash,
                input_hash=input_hash,
                provider=provider,
                force_refresh=force_refresh,
            )
            
            if cached:
                raw_output = cached.raw_output
                parsed_output = cached.parsed_output
                token_usage = cached.token_usage
                latency_ms = cached.latency_ms
                from_cache = True
                task_logger.info(f"Cache hit for sample {sample.sample_id}")
            else:
                media = None
                if sample.video_path or sample.image_path:
                    media = MediaInput(
                        video_path=sample.video_path,
                        image_paths=[sample.image_path] if sample.image_path else None,
                        text=sample.input_text,
                    )
                
                response = await adapter.generate(
                    prompt=prepared_prompt.user_prompt,
                    media=media,
                    system_prompt=prepared_prompt.system_prompt,
                    temperature=model_config.get("temperature", 0.7),
                    max_tokens=model_config.get("max_tokens", 4096),
                )
                
                if not response.success:
                    raise Exception(response.error or "Model generation failed")
                
                raw_output = response.raw_output
                parsed_output = response.parsed_output
                token_usage = response.token_usage
                latency_ms = int(response.latency_ms)
                from_cache = False
                
                await cache_service.set(
                    model_name=model_name,
                    prompt_hash=prompt_hash,
                    input_hash=input_hash,
                    raw_output=raw_output,
                    parsed_output=parsed_output,
                    token_usage=token_usage,
                    latency_ms=latency_ms,
                    provider=provider,
                    temperature=model_config.get("temperature"),
                )
                
                task_logger.info(f"API call for sample {sample.sample_id}, tokens: {token_usage}")
            
            gold_standard = sample.gold_standard or {}
            
            eval_result = await run_evaluation(
                sample_id=str(sample.id),
                raw_output=raw_output,
                parsed_output=parsed_output,
                gold_standard=gold_standard,
                input_text=sample.input_text or "",
                enable_judge=True,
            )
            
            eval_record = EvaluationResult(
                run_id=run.id,
                sample_id=sample.id,
                status=SampleStatus.COMPLETED.value,
                raw_output=raw_output,
                parsed_output=parsed_output,
                is_judged=eval_result.is_judged,
                score_breakdown=eval_result.score_breakdown,
                overall_score=eval_result.overall_score,
                objective_score=eval_result.objective_score,
                subjective_score=eval_result.subjective_score,
                latency_ms=latency_ms,
                token_usage=token_usage,
                judge_error=eval_result.judge_error,
                completed_at=datetime.utcnow(),
            )
            
            sample_session.add(eval_record)
            
            from sqlalchemy import update
            await sample_session.execute(
                update(Run)
                .where(Run.id == run.id)
                .values(progress_completed=Run.progress_completed + 1)
            )
            
            await sample_session.commit()
            
            elapsed = time.time() - sample_start_time
            task_logger.info(f"Sample {sample.sample_id} completed in {elapsed:.2f}s, from_cache={from_cache}")
            
            return {
                "sample_id": str(sample.id),
                "success": True,
                "cached": from_cache,
                "skipped": False,
                "latency_ms": latency_ms,
                "tokens": token_usage.get("total_token_count") if token_usage else 0,
            }
            
        except Exception as e:
            task_logger.error(f"Error processing sample {sample.sample_id}: {str(e)}")
            
            try:
                error_record = EvaluationResult(
                    run_id=run.id,
                    sample_id=sample.id,
                    status=SampleStatus.FAILED.value,
                    error_message=str(e),
                    completed_at=datetime.utcnow(),
                )
                
                sample_session.add(error_record)
                await sample_session.commit()
            except Exception as commit_error:
                task_logger.error(f"Failed to save error record: {commit_error}")
            
            return {
                "sample_id": str(sample.id),
                "success": False,
                "error": str(e),
            }
