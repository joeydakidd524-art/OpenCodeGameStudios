'use strict';
const test = require('node:test');
const assert = require('node:assert');
const core = require('./core');

test('delivery states only move forward', () => {
  assert.equal(core.nextState('sent', 'delivered'), 'delivered');
  assert.equal(core.nextState('delivered', 'read'), 'read');
  assert.equal(core.nextState('read', 'delivered'), null);
  assert.equal(core.nextState('delivered', 'delivered'), null);
  assert.equal(core.nextState(undefined, 'sent'), 'sent');
  assert.equal(core.nextState('sent', 'bogus'), null);
});

test('idempotency keys are stable across retries', () => {
  const m = { topic: 't', from: 'dev1', ts: 5, text: 'hi', id: 'abc' };
  assert.equal(core.messageKey(m), 'abc');
  const noId = { topic: 't', from: 'dev1', ts: 5, text: 'hi' };
  assert.equal(core.messageKey(noId), core.messageKey({ ...noId }));
  assert.notEqual(core.messageKey(noId), core.messageKey({ ...noId, text: 'other' }));
});

test('deduper drops redeliveries and stays bounded', () => {
  const first = core.createDeduper(100);
  assert.equal(first('a'), true);
  assert.equal(first('a'), false);
  assert.equal(first(''), true); // missing ids never block
  for (let i = 0; i < 200; i++) first('x' + i);
  assert.equal(first('a'), true); // old id was evicted
});

test('live traffic outranks background traffic', () => {
  assert.equal(core.priorityOf({ kind: 'trade' }), 'high');
  assert.equal(core.priorityOf({ kind: 'alert' }), 'high');
  assert.equal(core.priorityOf({ kind: 'msg' }), 'normal');
  assert.equal(core.priorityOf({ kind: 'typing' }), 'low');
});

test('offline queue delivers high priority first, oldest first within a class', () => {
  const q = [];
  core.enqueueOrdered(q, { id: 'n1', ts: 10, priority: 'normal' });
  core.enqueueOrdered(q, { id: 'l1', ts: 11, priority: 'low' });
  core.enqueueOrdered(q, { id: 'h2', ts: 20, priority: 'high' });
  core.enqueueOrdered(q, { id: 'h1', ts: 5, priority: 'high' });
  core.enqueueOrdered(q, { id: 'n2', ts: 1, priority: 'normal' });
  assert.deepEqual(q.map(x => x.id), ['h1', 'h2', 'n2', 'n1', 'l1']);
  assert.deepEqual(core.drainOrder(q).map(x => x.id), ['h1', 'h2', 'n2', 'n1', 'l1']);
});

test('moderation blocks oversized, untrusted links and blocked words', () => {
  const policy = { maxLen: 10, allowedLinkPrefixes: ['https://ntfy.envs.net/file/'], blockedWords: ['badword'] };
  const linkPolicy = { maxLen: 200, allowedLinkPrefixes: policy.allowedLinkPrefixes };
  assert.equal(core.moderate({ text: 'short' }, policy).action, 'allow');
  assert.equal(core.moderate({ text: 'way too long text' }, policy).reason, 'too_long');
  assert.equal(core.moderate({ text: 'see https://evil.example/x' }, linkPolicy).reason, 'untrusted_link');
  assert.equal(core.moderate({ text: 'see https://ntfy.envs.net/file/a.png' }, linkPolicy).action, 'allow');
  assert.equal(core.moderate({ text: 'contains BadWord here' }, { blockedWords: policy.blockedWords }).reason, 'blocked_word');
  assert.equal(core.moderate({ text: 'aaaaaaaaaaaaaaaaaaaa' }).reason, 'spam_repeat');
});

test('frames are validated and clamped', () => {
  const p = core.parseFrame(JSON.stringify({ type: 'publish', topic: 'room', text: 'x'.repeat(3000), id: 'i', kind: 'msg' }));
  assert.equal(p.text.length, 2000);
  assert.equal(core.parseFrame(JSON.stringify({ type: 'publish', topic: 'room' })), null);
  assert.equal(core.parseFrame('not json'), null);
  assert.deepEqual(core.parseFrame(JSON.stringify({ type: 'subscribe', topics: ['a', 'b'] })).topics, ['a', 'b']);
  assert.equal(core.parseFrame(JSON.stringify({ type: 'ack', id: 'm1', state: 'read' })).state, 'read');
});
