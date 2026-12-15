type Entry<T> = {
  request: Promise<T>;
  controller: AbortController;
  consumers: number;
  settled: boolean;
};

export class SharedRequests<T> {
  private entries = new Map<string, Entry<T>>();

  read(
    key: string,
    signal: AbortSignal,
    load: (signal: AbortSignal) => Promise<T>,
  ) {
    signal.throwIfAborted();
    let selected = this.entries.get(key);
    if (!selected) {
      const controller = new AbortController();
      const entry: Entry<T> = {
        request: Promise.resolve().then(() => load(controller.signal)),
        controller,
        consumers: 0,
        settled: false,
      };
      void entry.request.then(
        () => {
          entry.settled = true;
        },
        () => {
          entry.settled = true;
          if (this.entries.get(key) === entry) this.entries.delete(key);
        },
      );
      this.entries.set(key, entry);
      selected = entry;
    }
    const entry = selected;
    entry.consumers += 1;
    return new Promise<T>((resolve, reject) => {
      let finished = false;
      const cleanup = () => {
        if (finished) return false;
        finished = true;
        signal.removeEventListener("abort", cancel);
        entry.consumers -= 1;
        if (
          !entry.settled &&
          entry.consumers === 0 &&
          this.entries.get(key) === entry
        ) {
          this.entries.delete(key);
          entry.controller.abort();
        }
        return true;
      };
      const cancel = () => {
        if (cleanup()) reject(signal.reason);
      };
      signal.addEventListener("abort", cancel, { once: true });
      void entry.request.then(
        (value) => {
          if (cleanup()) resolve(value);
        },
        (error: unknown) => {
          if (cleanup()) reject(error);
        },
      );
    });
  }
}
