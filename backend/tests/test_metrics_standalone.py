"""
独立测试脚本 - 评测引擎核心逻辑测试

直接测试 metrics.py，不导入任何数据库相关代码。
"""

def test_metrics():
    """测试 metrics 模块"""
    print("=" * 60)
    print("Testing Evaluator Metrics")
    print("=" * 60)
    
    import importlib.util
    spec = importlib.util.spec_from_file_location("metrics", "app/services/evaluator/metrics.py")
    metrics = importlib.util.module_from_spec(spec)
    
    class MockModule:
        pass
    
    sys.modules['app'] = MockModule()
    sys.modules['app.services'] = MockModule()
    sys.modules['app.services.evaluator'] = MockModule()
    
    spec.loader.exec_module(metrics)
    
    print("\n[1] Schema Validity Test")
    print("-" * 40)
    
    valid_output = {
        "title": "Test bug",
        "steps": ["Step 1", "Step 2"],
        "expected": "Expected result",
        "actual": "Actual result",
        "severity": "high",
    }
    is_valid, missing = metrics.check_schema_validity(valid_output)
    print(f"  Valid Schema: {is_valid}")
    assert is_valid is True, "Valid schema should pass"
    print("  ✓ Valid schema passes")
    
    invalid_output = {
        "title": "Test bug",
        "steps": [],
    }
    is_valid, missing = metrics.check_schema_validity(invalid_output)
    print(f"  Invalid Schema: {is_valid}, Missing: {missing}")
    assert is_valid is False, "Invalid schema should fail"
    assert len(missing) > 0, "Should have missing fields"
    print("  ✓ Invalid schema detected")
    
    print("\n[2] Field Match Rate Test")
    print("-" * 40)
    
    predicted = {"title": "Bug", "os": "Windows", "browser": "Chrome"}
    gold = {"title": "Bug", "os": "Windows", "browser": "Chrome"}
    match_rate, _ = metrics.calculate_field_match_rate(predicted, gold)
    print(f"  Perfect Match: {match_rate}")
    assert match_rate == 1.0, "Perfect match should be 1.0"
    print("  ✓ Perfect match = 1.0")
    
    predicted = {"title": "Bug"}
    gold = {"title": "Bug", "os": "Windows"}
    match_rate, _ = metrics.calculate_field_match_rate(predicted, gold)
    print(f"  Partial Match: {match_rate}")
    assert match_rate == 0.5, "Partial match should be 0.5"
    print("  ✓ Partial match = 0.5")
    
    print("\n[3] Severity Alignment Test")
    print("-" * 40)
    
    predicted = {"severity": "high"}
    gold = {"severity": "high"}
    mae, correct = metrics.calculate_severity_alignment(predicted, gold)
    print(f"  Same Severity - MAE: {mae}, Correct: {correct}")
    assert mae == 0.0, "Same severity should have 0 MAE"
    assert correct is True, "Should be correct"
    print("  ✓ Correct severity detection works")
    
    predicted = {"severity": "low"}
    gold = {"severity": "critical"}
    mae, correct = metrics.calculate_severity_alignment(predicted, gold)
    print(f"  Wrong Severity - MAE: {mae:.2f}, Correct: {correct}")
    assert mae > 0, "Wrong severity should have MAE > 0"
    print("  ✓ Severity difference detected")
    
    print("\n[4] Step Similarity Test")
    print("-" * 40)
    
    predicted = ["Open browser", "Click login", "Verify success"]
    gold = ["Open browser", "Click login", "Verify success"]
    similarity = metrics.calculate_step_similarity(predicted, gold)
    print(f"  Identical Steps: {similarity}")
    assert similarity == 1.0, "Identical steps should be 1.0"
    print("  ✓ Identical steps = 1.0")
    
    predicted = ["Do something else"]
    gold = ["Open browser", "Click login"]
    similarity = metrics.calculate_step_similarity(predicted, gold)
    print(f"  Different Steps: {similarity}")
    assert similarity < 0.5, "Different steps should have low similarity"
    print("  ✓ Different steps detected")
    
    print("\n[5] Hard Metrics Calculation Test")
    print("-" * 40)
    
    predicted = {
        "title": "Login bug",
        "steps": ["Open browser", "Click login"],
        "expected": "User logged in",
        "actual": "Error shown",
        "severity": "high",
        "os": "Windows 11",
        "browser": "Chrome",
    }
    gold = predicted.copy()
    
    result = metrics.calculate_hard_metrics(predicted, gold)
    
    print(f"  Schema Valid: {result.schema_valid}")
    print(f"  Field Match Rate: {result.field_match_rate:.2f}")
    print(f"  Severity MAE: {result.severity_mae:.2f}")
    print(f"  Step Similarity: {result.step_similarity:.2f}")
    print(f"  Overall Score: {result.overall_score:.2f}")
    
    assert result.schema_valid is True
    assert result.field_match_rate == 1.0
    assert result.severity_mae == 0.0
    assert result.step_similarity == 1.0
    assert result.overall_score > 0.9, f"Perfect prediction should get >0.9, got {result.overall_score}"
    
    print("  ✓ Perfect prediction gets high score")
    
    print("\n" + "=" * 60)
    print("ALL TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    import sys
    test_metrics()
