'use strict';

const assert = require('assert');
const nodeFs = require('fs');

function element(tag, attributes, children) {
	return {
		tag: tag,
		attributes: attributes && typeof attributes === 'object' ? attributes : {},
		children: Array.isArray(children) ? children : children === undefined ? [] : [ children ],
		listeners: {},
		addEventListener: function(name, callback) { this.listeners[name] = callback; }
	};
}

function findElement(value, predicate) {
	if (!value || typeof value !== 'object')
		return null;
	if (Array.isArray(value)) {
		for (const child of value) {
			const found = findElement(child, predicate);
			if (found)
				return found;
		}
		return null;
	}
	if (predicate(value))
		return value;
	for (const child of value.children || []) {
		const found = findElement(child, predicate);
		if (found)
			return found;
	}
	return null;
}

function createPage(source, options) {
	const state = {
		execCalls: 0,
		hidden: 0,
		modals: [],
		notifications: [],
		uploadCalls: 0
	};
	const ui = {
		uploadFile: function() {
			state.uploadCalls++;
			return options.uploads.length ? options.uploads.shift()() : Promise.resolve({ size: 0 });
		},
		showModal: function(title, body) { state.modals.push({ title: title, body: body }); },
		hideModal: function() { state.hidden++; },
		addNotification: function(_section, content) { state.notifications.push(content); },
		createHandlerFn: function() { return function() {}; }
	};
	const L = {
		env: {},
		hasViewPermission: function() { return true; },
		bind: function(fn, self) {
			const args = Array.prototype.slice.call(arguments, 2);
			return fn.bind.apply(fn, [ self ].concat(args));
		},
		resolveDefault: function(value) { return Promise.resolve(value); },
		raise: function(_type, message) { throw new Error(message); }
	};
	const fs = {
		exec: function() {
			state.execCalls++;
			return options.execs.shift()();
		}
	};
	const rpc = { declare: function() { return function() { return Promise.resolve({}); }; } };
	const window = { location: { host: 'router' } };
	const factory = new Function('view', 'L', 'ui', 'fs', 'rpc', 'form', 'dom', 'E', 'confirm', '_', 'window', source);
	const page = factory(
		{ extend: function(value) { return value; } },
		L, ui, fs, rpc, {}, {}, element, function() { return true; },
		function(text) { return text; }, window
	);
	return { page: page, state: state };
}

function resolved(value) {
	return function() { return Promise.resolve(value); };
}

function rejected(message) {
	return function() { return Promise.reject(new Error(message)); };
}

async function run(source) {
	const timeout = createPage(source, {
		uploads: [],
		execs: [ rejected('RPC request timed out'), resolved({ code: 0, stderr: '' }) ]
	});
	const button = { firstChild: { data: 'Flash image...' } };
	await timeout.page.handleSysupgrade(0, false, { target: button });
	assert.strictEqual(timeout.state.hidden, 1, 'RPC timeout must close the blocking checking modal');
	assert.strictEqual(timeout.state.notifications.length, 1);
	assert.strictEqual(button.firstChild.data, 'Flash image...');
	await timeout.page.handleSysupgrade(0, false, { target: button });
	assert.strictEqual(timeout.state.execCalls, 2, 'a retry must issue a fresh image check');
	assert.strictEqual(timeout.state.modals[2].title, 'Flash image?');
	const retryContinue = findElement(timeout.state.modals[2].body, function(node) {
		return node.tag === 'button' && node.children.includes('Continue');
	});
	assert.strictEqual(retryContinue.disabled, undefined, 'a valid retry must enable continuation');

	const invalid = createPage(source, {
		uploads: [],
		execs: [ resolved({ code: 1, stderr: 'invalid image' }) ]
	});
	await invalid.page.handleSysupgrade(0, false, { target: { firstChild: {} } });
	assert.strictEqual(invalid.state.hidden, 0, 'the validation result must remain visible');
	const invalidBody = invalid.state.modals[1].body;
	const invalidText = JSON.stringify(invalidBody);
	assert.ok(invalidText.includes('Image check failed:'));
	assert.ok(invalidText.includes('invalid image'));
	const invalidContinue = findElement(invalidBody, function(node) {
		return node.tag === 'button' && node.children.includes('Continue');
	});
	assert.strictEqual(invalidContinue.disabled, true, 'invalid images must not continue by default');
	const force = findElement(invalidBody, function(node) {
		return node.tag === 'input' && node.attributes.type === 'checkbox' && node.listeners.change && node.checked !== true;
	});
	force.listeners.change({ target: { checked: true } });
	assert.strictEqual(invalidContinue.disabled, false, 'explicit force must enable continuation');

	const upload = createPage(source, {
		uploads: [ rejected('upload failed'), resolved({ size: 0 }) ],
		execs: [ resolved({ code: 0, stderr: '' }) ]
	});
	const uploadButton = { firstChild: { data: 'Flash image...' } };
	await upload.page.handleSysupgrade(0, false, { target: uploadButton });
	assert.strictEqual(upload.state.execCalls, 0, 'a failed upload must not execute sysupgrade');
	assert.strictEqual(upload.state.hidden, 1, 'an upload failure must leave no stale modal');
	assert.strictEqual(uploadButton.firstChild.data, 'Flash image...');
	await upload.page.handleSysupgrade(0, false, { target: uploadButton });
	assert.strictEqual(upload.state.execCalls, 1, 'upload failure must be recoverable');
	assert.strictEqual(upload.state.modals[1].title, 'Flash image?');
}

run(nodeFs.readFileSync(process.argv[2], 'utf8')).then(function() {
	console.log('sysupgrade UI behavior: PASS');
}).catch(function(error) {
	console.error(error.stack || error);
	process.exitCode = 1;
});
