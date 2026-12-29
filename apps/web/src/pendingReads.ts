// Share only concurrent metadata reads. Never cache a completed response.
let generation = 0;
let sessionGeneration = 0;
const pending = new Map<string, Promise<unknown>>();

export function readContextVersion() { return generation; }
export function sessionContextVersion() { return sessionGeneration; }
export function invalidatePermissionReads() { generation++; pending.clear(); }
export function invalidateReadContext() { sessionGeneration++; invalidatePermissionReads(); }
export function forgetPendingReads() { pending.clear(); }

export function coalesceRead<T>(path: string, load: () => Promise<T>): Promise<T> {
  const key = `${generation}:${path}`;
  const existing = pending.get(key);
  if (existing) return existing as Promise<T>;
  const result: Promise<T> = load().finally(() => {
    if (pending.get(key) === result) pending.delete(key);
  });
  pending.set(key, result);
  return result;
}
