import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { runsApi } from '../lib/runs';
import type { 
  Run, 
  RunCreate, 
  RunListResponse,
  EvaluationResultListResponse 
} from '../lib/runs';

export function useRuns(params?: { skip?: number; limit?: number; status?: string }) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['runs', params],
    queryFn: async () => {
      const response = await runsApi.list(params);
      return response.data;
    },
    refetchInterval: 5000,
  });

  return {
    runs: data?.items ?? [],
    total: data?.total ?? 0,
    isLoading,
    error,
    refetch,
  };
}

export function useRun(runId: string, enabled = true) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['run', runId],
    queryFn: async () => {
      const response = await runsApi.getById(runId);
      return response.data;
    },
    enabled,
    refetchInterval: (query) => {
      const run = query.state.data;
      if (run?.status === 'running' || run?.status === 'pending') {
        return 3000;
      }
      return false;
    },
  });

  return {
    run: data,
    isLoading,
    error,
    refetch,
  };
}

export function useRunResults(
  runId: string, 
  params?: { skip?: number; limit?: number; status?: string }
) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['runResults', runId, params],
    queryFn: async () => {
      const response = await runsApi.getResults(runId, params);
      return response.data;
    },
    enabled: !!runId,
  });

  return {
    results: data?.items ?? [],
    total: data?.total ?? 0,
    page: data?.page ?? 1,
    pageSize: data?.page_size ?? 20,
    isLoading,
    error,
    refetch,
  };
}

export function useCreateRun() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: RunCreate) => {
      const response = await runsApi.create(data);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });
}

export function useDeleteRun() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (runId: string) => {
      await runsApi.delete(runId);
      return runId;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });
}

export function useCancelRun() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (runId: string) => {
      const response = await runsApi.cancel(runId);
      return response.data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(['run', data.id], data);
    },
  });
}
