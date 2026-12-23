def fixture():
    amounts=('subtotal','discount','net','vat','shipping','total')
    return {'sites':[{'name':'Synthetic discovery','baseURL':'http://127.0.0.1:8765','api':[{'path':'/api','method':'GET'}],'pricing':{'rule':'synthetic','cases':[{'id':'synthetic-price','page':'/price','api':'/quote','sku':'synthetic','quantity':1,'coupon':'','expected':dict.fromkeys(amounts,0)}],'selectors':{k:'#'+k for k in (*amounts,'quantity','coupon','apply','ready')}},'sandbox':{'approved':True,'payment':{'path':'/payment','ledger':'/payment-ledger','amount':100,'currency':'EUR'},'crm':{'path':'/crm','ledger':'/crm-ledger'}}}]}
def inventory_gate(base,full,expected):
    conditional={'api.spec.ts','pricing.spec.ts','sandbox.spec.ts'}
    if not conditional<=expected: return False
    def valid(r,names):
        return r['status']=='PASS' and r['exit_code']==0 and set(r['listed_names'])==names and r['listed_files']==len(names)
    return valid(base,expected-conditional) and base['listed_tests']==100 and valid(full,expected) and full['listed_tests']>0
