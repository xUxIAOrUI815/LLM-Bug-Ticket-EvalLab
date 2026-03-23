import { useQuery } from '@tanstack/react-query';
import { registryApi } from '../lib/registry';
import type { RegistryDataset, RegistryPrompt, RegistryModel } from '../lib/registry';

export function useRegistry() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['registry'],
    queryFn: async () => {
      const response = await registryApi.getAll();
      return response.data;
    },
    staleTime: 5 * 60 * 1000,
  });

  return {
    datasets: data?.datasets ?? [],
    prompts: data?.prompts ?? [],
    models: data?.models ?? [],
    isLoading,
    error,
    refetch,
  };
}

export function useDatasets() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['datasets'],
    queryFn: async () => {
      const response = await registryApi.getDatasets();
      return response.data;
    },
    staleTime: 5 * 60 * 1000,
  });

  return {
    datasets: data ?? [],
    isLoading,
    error,
    refetch,
  };
}

export function usePrompts() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['prompts'],
    queryFn: async () => {
      const response = await registryApi.getPrompts();
      return response.data;
    },
    staleTime: 5 * 60 * 1000,
  });

  return {
    prompts: data ?? [],
    isLoading,
    error,
    refetch,
  };
}

export function useModels() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['models'],
    queryFn: async () => {
      const response = await registryApi.getModels();
      return response.data;
    },
    staleTime: 5 * 60 * 1000,
  });

  return {
    models: data ?? [],
    isLoading,
    error,
    refetch,
  };
}
