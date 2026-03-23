import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { 
  Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter 
} from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { 
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue 
} from "../components/ui/select";
import { useDatasets, usePrompts, useModels, useCreateRun } from "../hooks";
import type { ModelConfig } from "../lib/runs";

export function CreateRunPage() {
  const navigate = useNavigate();
  const { datasets, isLoading: datasetsLoading } = useDatasets();
  const { prompts, isLoading: promptsLoading } = usePrompts();
  const { models, isLoading: modelsLoading } = useModels();
  const createRun = useCreateRun();

  const [selectedDataset, setSelectedDataset] = useState<string>("");
  const [selectedPrompt, setSelectedPrompt] = useState<string>("");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [customPrompt, setCustomPrompt] = useState<string>("");
  const [useCustomPrompt, setUseCustomPrompt] = useState<boolean>(false);

  const [temperature, setTemperature] = useState<number>(0.7);
  const [maxTokens, setMaxTokens] = useState<number>(4096);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!selectedDataset || !selectedModel) {
      return;
    }

    if (!useCustomPrompt && !selectedPrompt) {
      return;
    }
    
    const selectedModelData = models.find(m => m.name === selectedModel);
    
    const modelConfig: ModelConfig = {
      provider: selectedModelData?.provider || "siliconflow",
      name: selectedModel,
      temperature,
      top_p: 0.95,
      top_k: 64,
      max_tokens: maxTokens,
    };

    try {
      const result = await createRun.mutateAsync({
        dataset_id: selectedDataset,
        prompt_id: selectedPrompt,
        model_config: modelConfig,
        custom_prompt: useCustomPrompt ? customPrompt : undefined,
      });

      navigate(`/runs/${result.run_id}`);
    } catch (error) {
      console.error("Failed to create run:", error);
    }
  };

  const isLoading = datasetsLoading || promptsLoading || modelsLoading;

  return (
    <div className="container mx-auto py-8 max-w-4xl">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Create New Evaluation Run</h1>
        <p className="text-muted-foreground mt-2">
          Configure and launch a new bug ticket evaluation experiment
        </p>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="space-y-6">
          {/* Dataset Selection */}
          <Card>
            <CardHeader>
              <CardTitle>Dataset</CardTitle>
              <CardDescription>
                Select a dataset for evaluation
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Select 
                value={selectedDataset} 
                onValueChange={setSelectedDataset}
                disabled={isLoading}
              >
                <SelectTrigger>
                  <SelectValue placeholder="Select a dataset" />
                </SelectTrigger>
                <SelectContent>
                  {datasets.map((dataset) => (
                    <SelectItem key={dataset.id} value={dataset.id}>
                      {dataset.name} (v{dataset.version}) - {dataset.total_samples} samples
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </CardContent>
          </Card>

          {/* Model Selection */}
          <Card>
            <CardHeader>
              <CardTitle>Model Configuration</CardTitle>
              <CardDescription>
                Select the LLM model to evaluate
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="text-sm font-medium mb-2 block">Model</label>
                <Select 
                  value={selectedModel} 
                  onValueChange={setSelectedModel}
                  disabled={isLoading}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Select a model" />
                  </SelectTrigger>
                  <SelectContent>
                    {models.map((model) => (
                      <SelectItem key={model.name} value={model.name}>
                        {model.display_name} ({model.provider})
                        {model.supports_video && " - Video"}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm font-medium mb-2 block">
                    Temperature: {temperature}
                  </label>
                  <Input
                    type="number"
                    min="0"
                    max="2"
                    step="0.1"
                    value={temperature}
                    onChange={(e) => setTemperature(parseFloat(e.target.value))}
                  />
                </div>
                <div>
                  <label className="text-sm font-medium mb-2 block">
                    Max Tokens: {maxTokens}
                  </label>
                  <Input
                    type="number"
                    min="1"
                    max="32000"
                    value={maxTokens}
                    onChange={(e) => setMaxTokens(parseInt(e.target.value))}
                  />
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Prompt Selection */}
          <Card>
            <CardHeader>
              <CardTitle>Prompt Configuration</CardTitle>
              <CardDescription>
                Choose a prompt template or write custom prompt
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center space-x-2">
                <input
                  type="checkbox"
                  id="useCustomPrompt"
                  checked={useCustomPrompt}
                  onChange={(e) => setUseCustomPrompt(e.target.checked)}
                  className="rounded border-gray-300"
                />
                <label htmlFor="useCustomPrompt" className="text-sm font-medium">
                  Use custom prompt
                </label>
              </div>

              {useCustomPrompt ? (
                <div>
                  <label className="text-sm font-medium mb-2 block">
                    Custom Prompt
                  </label>
                  <textarea
                    className="w-full h-40 rounded-md border border-input bg-background px-3 py-2 text-sm font-mono"
                    value={customPrompt}
                    onChange={(e) => setCustomPrompt(e.target.value)}
                    placeholder="Enter your custom prompt template..."
                  />
                </div>
              ) : (
                <Select 
                  value={selectedPrompt} 
                  onValueChange={setSelectedPrompt}
                  disabled={isLoading}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Select a prompt template" />
                  </SelectTrigger>
                  <SelectContent>
                    {prompts.map((prompt) => (
                      <SelectItem key={prompt.id} value={prompt.id}>
                        {prompt.name} (v{prompt.version})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            </CardContent>
          </Card>

          {/* Submit */}
          <Card>
            <CardFooter className="flex justify-end space-x-4">
              <Button
                type="button"
                variant="outline"
                onClick={() => navigate("/")}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={
                  !selectedDataset || 
                  !selectedModel || 
                  (!useCustomPrompt && !selectedPrompt) ||
                  (useCustomPrompt && !customPrompt) ||
                  createRun.isPending
                }
              >
                {createRun.isPending ? "Creating..." : "Create Run"}
              </Button>
            </CardFooter>
          </Card>
        </div>
      </form>
    </div>
  );
}
