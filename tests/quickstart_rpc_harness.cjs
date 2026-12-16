'use strict';

const assert = require('assert');
const request = require(process.argv[2]);

let calls;
let responses;
global.AbortSignal = { timeout: milliseconds => ({ milliseconds }) };
global.setTimeout = callback => { callback(); return 0; };
global.fetch = (url, options) => {
	calls.push({ url, options });
	const next = responses.shift();
	return typeof next === 'function' ? next() : Promise.resolve(next);
};

function response(status, value) {
	return {
		status,
		statusText: status === 200 ? 'OK' : 'Forbidden',
		json: () => typeof value === 'function' ? value() : Promise.resolve(value)
	};
}

async function rejects(promise, text) {
	let error;
	try {
		await promise;
	} catch (value) {
		error = value;
	}
	assert.ok(error !== undefined, 'request must reject');
	assert.ok(String(error).includes(text), String(error));
}

(async () => {
	calls = [];
	responses = [() => Promise.reject(new Error('timeout')), response(200, { ok: true })];
	const recovered = await request('/status', { method: 'GET' });
	assert.deepStrictEqual(recovered.data, { ok: true });
	assert.strictEqual(calls.length, 2, 'a transient GET failure must retry once');
	assert.deepStrictEqual(calls.map(call => call.options.signal.milliseconds), [5000, 5000]);

	calls = [];
	responses = [() => Promise.reject(new Error('timeout'))];
	await rejects(request('/reboot', { method: 'POST' }), 'timeout');
	assert.strictEqual(calls.length, 1, 'POST must never be replayed');

	calls = [];
	responses = [response(403, { error: 'Forbidden' })];
	await rejects(request('/status', { method: 'GET' }), '403');
	assert.strictEqual(calls.length, 1, 'an authentication response must not be retried');

	calls = [];
	responses = [response(200, () => Promise.reject(new Error('invalid JSON')))];
	await rejects(request('/status', { method: 'GET' }), 'invalid JSON');
	assert.strictEqual(calls.length, 1, 'an invalid response must not trigger another request');

	calls = [];
	responses = [() => Promise.reject(new Error('first timeout')), () => Promise.reject(new Error('second timeout'))];
	await rejects(request('/status', {}), 'second timeout');
	assert.strictEqual(calls.length, 2, 'GET retry must remain bounded');
	console.log('QuickStart RPC behavior: PASS');
})().catch(error => {
	console.error(error.stack || error);
	process.exitCode = 1;
});
