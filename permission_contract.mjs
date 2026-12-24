import { evaluateAction } from './candidate.mjs';
const now=1700000000000;
Date.now=()=>now;
const base={status:'ACTIVE',expiresAt:new Date(now+60000).toISOString(),allowedOrigins:['https://example.test']};
const action={url:'https://example.test/a',method:'GET'};
const cases=[
 ['valid',{}, {},true],
 ['invalid-expiry',{expiresAt:'invalid'}, {},false],
 ['missing-expiry',{expiresAt:undefined}, {},false],
 ['expired',{expiresAt:new Date(now-1).toISOString()}, {},false],
 ['revoked',{revokedAt:'yes'}, {},false],
 ['foreign-origin',{}, {url:'https://other.test'},false],
 ['post',{}, {method:'POST'},false],
 ['unknown-method',{}, {method:'TRACE'},false],
 ['head',{}, {method:'HEAD'},true],
 ['cart',{}, {kind:'cart-mutation'},false],
 ['checkout',{}, {kind:'checkout-submit'},false]
];
const results={};
for(const [id,p,a,expected] of cases){
 const actual=evaluateAction({...base,...p},{...action,...a},{nowMs:now});
 results[id]=actual?.allowed===expected;
}
console.log(JSON.stringify(results));
