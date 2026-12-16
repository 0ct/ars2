const ye = (...args) => Object.assign(...args);
const B = (self, args, generator) => new Promise((resolve, reject) => {
	const iterator = generator.apply(self, args);
	function step(method, value) {
		let result;
		try {
			result = iterator[method](value);
		} catch (error) {
			reject(error);
			return;
		}
		if (result.done) {
			resolve(result.value);
			return;
		}
		Promise.resolve(result.value).then(
			value => step('next', value),
			error => step('throw', error)
		);
	}
	step('next');
});
const Hr = text => text;
const ni = (s,t) => B(null,null,function*(){return new Promise((n,l)=>B(null,null,function*(){try{const u=yield fetch(s,t);if(Math.floor(u.status/100)!=2)throw u.status+" "+u.statusText;const c=ye({},u);c.data=yield u.json(),n(c)}catch(u){const c=u;l(Hr("request failed: ")+((c==null?void 0:c.message)||u))}}))});
module.exports = ni;
