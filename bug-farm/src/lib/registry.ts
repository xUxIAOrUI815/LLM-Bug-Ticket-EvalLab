import api from './api';

export interface RegistryDataset {
  id: string;
  name: string;
  version: string;
  description?: string;
  input_type: string;
  total_samples: number;
}

export interface RegistryPrompt {
  id: string;
  name: string;
  version: string;
  description?: string;
  input_type: string;
}

export interface RegistryModel {
  provider: string;
  name: string;
  display_name: string;
  supports_video: boolean;
  supports_images: boolean;
  max_tokens: number;
  description: string;
}

export interface RegistryResponse {
  datasets: RegistryDataset[];
  prompts: RegistryPrompt[];
  models: RegistryModel[];
}

export const registryApi = {
  getAll: () => api.get<RegistryResponse>('/api/v1/registry'),
  getDatasets: () => api.get<RegistryDataset[]>('/api/v1/registry/datasets'),
  getPrompts: () => api.get<RegistryPrompt[]>('/api/v1/registry/prompts'),
  getModels: () => api.get<RegistryModel[]>('/api/v1/registry/models'),
};
