import test from "node:test";
import assert from "node:assert/strict";
import { startPresence } from "../src/presence.js";

const settle = () => new Promise((resolve) => setImmediate(resolve));

test("presence starts immediately, waits for responses, and stops on cleanup", async () => {
  let finish;
  let signal;
  const scheduled = [];
  const canceled = [];
  const stop = startPresence(
    (value) => {
      signal = value;
      return new Promise((resolve) => {
        finish = resolve;
      });
    },
    {
      schedule: (callback, interval) => {
        scheduled.push({ callback, interval });
        return 42;
      },
      cancel: (timer) => canceled.push(timer),
    },
  );
  assert.equal(scheduled.length, 0);
  finish();
  await settle();
  assert.equal(scheduled.length, 1);
  assert.equal(scheduled[0].interval, 30000);
  stop();
  assert.equal(signal.aborted, true);
  assert.deepEqual(canceled, [42]);
  await scheduled[0].callback();
  assert.equal(scheduled.length, 1);
});

test("transient failures retry but authentication and permission failures stop", async () => {
  for (const status of [503, 401, 403]) {
    let scheduled = 0;
    const stop = startPresence(
      async () => {
        throw { status };
      },
      {
        schedule: () => {
          scheduled++;
          return 1;
        },
        cancel: () => {},
      },
    );
    await settle();
    assert.equal(scheduled, status === 503 ? 1 : 0);
    stop();
  }
});

test("an in-flight heartbeat cannot restart the loop after logout", async () => {
  let finish;
  let scheduled = 0;
  const stop = startPresence(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
    {
      schedule: () => {
        scheduled++;
      },
      cancel: () => {},
    },
  );
  stop();
  finish();
  await settle();
  assert.equal(scheduled, 0);
});
