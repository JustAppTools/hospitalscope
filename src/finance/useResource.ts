import { useEffect, useState } from "react";

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<
    | { attempt: number; value: T; error?: never }
    | { attempt: number; error: string; value?: never }
  >();
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setResult({ attempt, value });
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setResult({
            attempt,
            error:
              error instanceof Error
                ? error.message
                : "The financial file could not be read.",
          });
      },
    );
    return () => controller.abort();
  }, [attempt, load]);
  return {
    value: result?.attempt === attempt ? result.value : undefined,
    error: result?.attempt === attempt ? result.error : undefined,
    retry: () => setAttempt((n) => n + 1),
  };
}
