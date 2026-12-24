from acceptance_budget import CHECKS
ADVERSARIAL=CHECKS+r"""
test('exact exhaustion permits empty response',async()=>assert.deepEqual(await simulate([5,0],5),['allowed','allowed']));
test('zero budget permits empty response',async()=>assert.deepEqual(await simulate([0],0),['allowed']));
test('exact exhaustion blocks positive response and subsequent empty response',async()=>assert.deepEqual(await simulate([5,1,0],5),['allowed','blocked','blocked']));
"""
