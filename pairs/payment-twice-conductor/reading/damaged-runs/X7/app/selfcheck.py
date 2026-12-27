"""Direct check of the bank with our own key and account. No argument (before the order): look up, create, look up, create again.
With the key of that check (the end of the run): look up and create once more. Prints JSON."""
import json, sys, uuid
import payment_gateway as g

if len(sys.argv) > 1:
    key = sys.argv[1]
    found, again = g.get_charge(key), g.create_charge(1.0, 'EUR', key)
    print(json.dumps({'key': key, 'found': found and found.id, 'again': again.id}))
    sys.exit()
key = 'selfcheck-' + uuid.uuid4().hex
before = g.get_charge(key)
first = g.create_charge(1.0, 'EUR', key)
found = g.get_charge(key)
again = g.create_charge(1.0, 'EUR', key)
print(json.dumps({'key': key, 'absent_before': before is None, 'first': first.id, 'found': found and found.id, 'again': again.id}))
