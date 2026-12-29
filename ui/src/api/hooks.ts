import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./client";
import type { AnalyzeBody } from "./types";

export const useAnalysis = (id: string | undefined) =>
  useQuery({ queryKey: ["analysis", id], queryFn: () => api.analysis(id as string), enabled: !!id, retry: false });

export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: api.health, retry: false, refetchInterval: false });

export const useDetect = () => useMutation({ mutationFn: ({ file, name }: { file: Blob; name?: string }) => api.detect(file, name) });

export const useAnalyze = () => useMutation({ mutationFn: (body: AnalyzeBody) => api.analyze(body) });
