/**
 * Event-driven in-process PubSub backing GraphQL Subscriptions over SSE (zero polling).
 */
export interface ProjectEvent {
  revision: number;
  type: string;
  project: string;
}

type Listener = (event: ProjectEvent) => void;

export class ProjectEventBus {
  readonly #listeners = new Map<string, Set<Listener>>();
  readonly #revisions = new Map<string, number>();

  revision(project: string): number {
    return this.#revisions.get(project) ?? 0;
  }

  publish(project: string, type: string): ProjectEvent {
    const rev = this.revision(project) + 1;
    this.#revisions.set(project, rev);
    const event: ProjectEvent = { revision: rev, type, project };
    const subs = this.#listeners.get(project);
    if (subs) {
      for (const fn of subs) fn(event);
    }
    return event;
  }

  async *subscribe(project: string): AsyncGenerator<ProjectEvent, void, void> {
    const queue: ProjectEvent[] = [];
    let wake: (() => void) | null = null;

    const push: Listener = (ev) => {
      queue.push(ev);
      if (wake) {
        const fn = wake;
        wake = null;
        fn();
      }
    };

    let set = this.#listeners.get(project);
    if (!set) {
      set = new Set();
      this.#listeners.set(project, set);
    }
    set.add(push);

    try {
      // Emit immediate connected snapshot so subscribers never need an initial poll.
      yield { revision: this.revision(project), type: "connected", project };
      while (true) {
        if (queue.length === 0) {
          await new Promise<void>((res) => {
            wake = res;
          });
        }
        while (queue.length > 0) {
          const next = queue.shift();
          if (next) yield next;
        }
      }
    } finally {
      set.delete(push);
      if (set.size === 0) this.#listeners.delete(project);
    }
  }
}
