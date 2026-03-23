import api from './api';

export type RunStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
export type SampleStatus = 'pending' | 'processing' | 'completed' | 'failed' | 'skipped';

export interface ModelConfig {
  provider: string;
  name: string;
  temperature: number;
  top_p: number;
  top_k: number;
  max_tokens: number;
}

export interface RunConfig {
  max_concurrent: number;
  retry_attempts: number;
  retry_delay: number;
  max_video_frames: number;
}

export interface RunProgress {
  total: number;
  completed: number;
  failed: number;
  pending: number;
}

export interface RunMetrics {
  success_rate?: number;
  avg_latency_ms?: number;
  avg_tokens?: number;
  field_match_rate?: number;
  step_overlap?: number;
}

export interface Run {
  id: string;
  run_id: string;
  dataset_id: string;
  prompt_id: string;
  model_config?: ModelConfig;
  llm_config?: ModelConfig;
  run_config?: RunConfig;
  status: RunStatus;
  progress: RunProgress;
  metrics?: RunMetrics;
  error_message?: string;
  created_at: string;
  started_at?: string;
  completed_at?: string;
}

export interface RunCreate {
  dataset_id: string;
  prompt_id: string;
  model_config: ModelConfig;
  run_config?: RunConfig;
  custom_prompt?: string;
}

export interface RunCreateResponse {
  run_id: string;
  task_id: string;
  message: string;
}

export interface RunListResponse {
  total: number;
  items: Run[];
}

export interface EvaluationResult {
  id: string;
  run_id: string;
  sample_id: string;
  status: SampleStatus;
  raw_output?: string;
  parsed_output?: Record<string, unknown>;
  parse_error?: string;
  schema_errors?: string[];
  scores?: Record<string, unknown>;
  overall_score?: number;
  latency_ms?: number;
  token_usage?: Record<string, number>;
  error_message?: string;
  retry_count: number;
  created_at: string;
  completed_at?: string;
}

export interface EvaluationResultListResponse {
  total: number;
  items: EvaluationResult[];
  page: number;
  page_size: number;
}

export const runsApi = {
  create: (data: RunCreate) => 
    api.post<RunCreateResponse>('/api/v1/runs', data),
  
  getById: (runId: string) => 
    api.get<Run>(`/api/v1/runs/${runId}`),
  
  list: (params?: { skip?: number; limit?: number; status?: string }) => 
    api.get<RunListResponse>('/api/v1/runs', { params }),
  
  delete: (runId: string) => 
    api.delete(`/api/v1/runs/${runId}`),
  
  cancel: (runId: string) => 
    api.post<Run>(`/api/v1/runs/${runId}/cancel`),
  
  getResults: (runId: string, params?: { skip?: number; limit?: number; status?: string }) => 
    api.get<EvaluationResultListResponse>(`/api/v1/runs/${runId}/results`, { params }),
  
  getResult: (runId: string, resultId: string) => 
    api.get<EvaluationResult>(`/api/v1/runs/${runId}/results/${resultId}`),
};
