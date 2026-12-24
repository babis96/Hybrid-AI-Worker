const test=require('node:test');
const assert=require('node:assert/strict');
const {cpExtract}=require('./cp003.js');
const e={nonce:'a'.repeat(32),before_sha256:'b'.repeat(64),path:'a.mjs',replacement:'export const x="]";'};
const raw=x=>'CP003_PROPOSAL:'+JSON.stringify([x]);
test('extract and deduplicate',()=>assert.equal(cpExtract(raw(e)+'\n'+raw(e)).length,1));
test('conflicting nonce',()=>assert.throws(()=>cpExtract(raw(e)+'\n'+raw({...e,replacement:'different'}))));
test('reject invalid identity',()=>assert.deepEqual(cpExtract(raw({...e,nonce:'bad'})),[]));
test('multiple nonces',()=>assert.equal(cpExtract(raw(e)+'\n'+raw({...e,nonce:'c'.repeat(32)})).length,2));
