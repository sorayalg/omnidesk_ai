// Schedule after each response so slow requests never create overlapping beats.
export function startPresence(
  heartbeat,
  { interval = 30000, schedule = setTimeout, cancel = clearTimeout } = {},
) {
  let stopped = false;
  let timer;
  let controller;
  async function beat() {
    if (stopped) return;
    controller = new AbortController();
    try {
      await heartbeat(controller.signal);
    } catch (failure) {
      if (failure.status === 401 || failure.status === 403) stopped = true;
      // Transient network and Redis failures retry without disrupting the page.
    } finally {
      if (!stopped) timer = schedule(beat, interval);
    }
  }
  beat();
  return () => {
    stopped = true;
    cancel(timer);
    controller?.abort();
  };
}
