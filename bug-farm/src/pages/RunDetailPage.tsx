import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { 
  Card, CardHeader, CardTitle, CardDescription, CardContent 
} from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Progress } from "../components/ui/progress";
import { StatusBadge } from "../components/StatusBadge";
import { JSONViewer, JSONDiffViewer } from "../components/JSONViewer";
import { useRun, useRunResults, useCancelRun, useDeleteRun } from "../hooks";
import { 
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar
} from "recharts";
import { 
  ArrowLeft, Play, Pause, Trash2, Clock, Zap, Award, AlertTriangle,
  ChevronLeft, ChevronRight, RefreshCw
} from "lucide-react";

export function RunDetailPage() {
  const { runId } = useParams<{ runId: string }>();
  const { run, isLoading: runLoading, refetch: refetchRun } = useRun(runId || "", !!runId);
  const { results, total, isLoading: resultsLoading, refetch: refetchResults } = useRunResults(runId || "", { limit: 100 });
  const cancelRun = useCancelRun();
  const deleteRun = useDeleteRun();

  const [selectedResultIndex, setSelectedResultIndex] = useState(0);

  if (runLoading) {
    return (
      <div className="container mx-auto py-8">
        <div className="text-center">Loading...</div>
      </div>
    );
  }

  if (!run) {
    return (
      <div className="container mx-auto py-8">
        <div className="text-center">Run not found</div>
      </div>
    );
  }

  const progressValue = run.progress.total > 0 
    ? (run.progress.completed / run.progress.total) * 100 
    : 0;

  const handleCancel = async () => {
    if (runId) {
      await cancelRun.mutateAsync(runId);
    }
  };

  const handleDelete = async () => {
    if (runId && confirm("Are you sure you want to delete this run?")) {
      await deleteRun.mutateAsync(runId);
      window.location.href = "/";
    }
  };

  const currentResult = results[selectedResultIndex];

  const metricsData = [
    { metric: "Success Rate", value: (run.metrics?.success_rate || 0) * 100 },
    { metric: "JSON Parse", value: (run.metrics?.field_match_rate || 0) * 100 },
    { metric: "Step Match", value: (run.metrics?.step_overlap || 0) * 100 },
  ];

  const radarData = [
    { metric: "Speed", score: Math.min(100, (run.metrics?.avg_latency_ms || 0) / 50) },
    { metric: "Accuracy", score: (run.metrics?.field_match_rate || 0) * 100 },
    { metric: "Completeness", score: (run.metrics?.step_overlap || 0) * 100 },
    { metric: "Tokens", score: Math.min(100, 100 - ((run.metrics?.avg_tokens || 0) / 100)) },
  ];

  return (
    <div className="container mx-auto py-8">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center space-x-4">
          <Link to="/">
            <Button variant="ghost" size="icon">
              <ArrowLeft className="h-5 w-5" />
            </Button>
          </Link>
          <div>
            <h1 className="text-2xl font-bold">{run.run_id}</h1>
            <p className="text-muted-foreground">
              {run.model_config.provider} / {run.model_config.name}
            </p>
          </div>
        </div>
        <div className="flex items-center space-x-2">
          {run.status === "running" || run.status === "pending" ? (
            <Button variant="outline" onClick={handleCancel} disabled={cancelRun.isPending}>
              <Pause className="h-4 w-4 mr-2" />
              Cancel
            </Button>
          ) : null}
          <Button variant="destructive" onClick={handleDelete} disabled={deleteRun.isPending}>
            <Trash2 className="h-4 w-4 mr-2" />
            Delete
          </Button>
          <Button variant="outline" onClick={() => { refetchRun(); refetchResults(); }}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Status & Progress */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Status</CardTitle>
          </CardHeader>
          <CardContent>
            <StatusBadge status={run.status} className="text-lg px-4 py-2" />
            <div className="mt-4">
              <div className="flex justify-between text-sm mb-2">
                <span>Progress</span>
                <span>{run.progress.completed} / {run.progress.total}</span>
              </div>
              <Progress value={progressValue} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Performance</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <div className="flex justify-between">
              <span className="flex items-center text-muted-foreground">
                <Clock className="h-4 w-4 mr-2" /> Avg Latency
              </span>
              <span className="font-medium">{run.metrics?.avg_latency_ms?.toFixed(0) || "-"} ms</span>
            </div>
            <div className="flex justify-between">
              <span className="flex items-center text-muted-foreground">
                <Zap className="h-4 w-4 mr-2" /> Avg Tokens
              </span>
              <span className="font-medium">{run.metrics?.avg_tokens?.toFixed(0) || "-"}</span>
            </div>
            <div className="flex justify-between">
              <span className="flex items-center text-muted-foreground">
                <Award className="h-4 w-4 mr-2" /> Success Rate
              </span>
              <span className="font-medium">
                {run.metrics?.success_rate ? `${(run.metrics.success_rate * 100).toFixed(1)}%` : "-"}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Metrics Overview</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={120}>
              <BarChart data={metricsData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="metric" fontSize={10} />
                <YAxis fontSize={10} />
                <Tooltip />
                <Bar dataKey="value" fill="#3b82f6" />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Results Section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Results List */}
        <Card>
          <CardHeader>
            <CardTitle>Evaluation Results</CardTitle>
            <CardDescription>
              {total} samples evaluated
            </CardDescription>
          </CardHeader>
          <CardContent>
            {resultsLoading ? (
              <div className="text-center py-8">Loading results...</div>
            ) : results.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                No results yet
              </div>
            ) : (
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {results.map((result, index) => (
                  <div
                    key={result.id}
                    className={`flex items-center justify-between p-3 rounded-lg cursor-pointer transition-colors ${
                      selectedResultIndex === index 
                        ? "bg-primary text-primary-foreground" 
                        : "hover:bg-muted"
                    }`}
                    onClick={() => setSelectedResultIndex(index)}
                  >
                    <div>
                      <div className="font-medium">Sample {index + 1}</div>
                      <div className={`text-sm ${selectedResultIndex === index ? "text-primary-foreground/70" : "text-muted-foreground"}`}>
                        {result.latency_ms?.toFixed(0) || "-"} ms
                      </div>
                    </div>
                    <StatusBadge status={result.status} variant={selectedResultIndex === index ? "secondary" : "default"} />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Result Detail */}
        <Card>
          <CardHeader>
            <CardTitle>Result Detail</CardTitle>
            <CardDescription>
              Sample {selectedResultIndex + 1}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {currentResult ? (
              <div className="space-y-4">
                {currentResult.status === "failed" ? (
                  <div className="p-4 bg-destructive/10 border border-destructive rounded-lg">
                    <div className="flex items-center text-destructive font-medium mb-2">
                      <AlertTriangle className="h-4 w-4 mr-2" />
                      Error
                    </div>
                    <div className="text-sm font-mono">{currentResult.error_message}</div>
                  </div>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-4 text-sm">
                      <div>
                        <span className="text-muted-foreground">Latency:</span>{" "}
                        <span className="font-medium">{currentResult.latency_ms?.toFixed(0)} ms</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Tokens:</span>{" "}
                        <span className="font-medium">{currentResult.token_usage?.total_token_count || "-"}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Score:</span>{" "}
                        <span className="font-medium">{currentResult.overall_score?.toFixed(2) || "-"}</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Retries:</span>{" "}
                        <span className="font-medium">{currentResult.retry_count}</span>
                      </div>
                    </div>

                    {currentResult.parsed_output && (
                      <div>
                        <h4 className="font-medium mb-2">Predicted Output</h4>
                        <JSONViewer data={currentResult.parsed_output} collapsed={true} />
                      </div>
                    )}
                  </>
                )}
              </div>
            ) : (
              <div className="text-center py-8 text-muted-foreground">
                Select a result to view details
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Radar Chart */}
      {run.status === "completed" && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Quality Radar</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={300}>
              <RadarChart data={radarData}>
                <PolarGrid />
                <PolarAngleAxis dataKey="metric" />
                <PolarRadiusAxis angle={30} domain={[0, 100]} />
                <Radar
                  name="Score"
                  dataKey="score"
                  stroke="#3b82f6"
                  fill="#3b82f6"
                  fillOpacity={0.3}
                />
              </RadarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
