import test from 'node:test';
import assert from 'node:assert/strict';
import { deadline, remaining } from '../src/sharing/shared.ts';
test('server-relative countdown handles skew, suspended tabs and expiry', () => {
  const end = deadline(
    { expires_at: '2026-12-01T04:00:00Z', server_time: '2026-12-01T02:00:00Z' },
    5000,
  );
  assert.equal(remaining(end, 6000), '01:59:59');
  assert.equal(remaining(end, end - 15000), '00:00:15');
  assert.equal(remaining(end, end + 5000), '00:00:00');
});
