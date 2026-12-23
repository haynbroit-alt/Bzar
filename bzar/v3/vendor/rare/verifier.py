import hashlib,struct,json
p=open("payload.bin","rb").read(); c=json.load(open("certificat.json"))
ph=hashlib.sha256(p).digest(); assert ph.hex()==c["payload_sha256"]
proof=hashlib.sha256(ph+struct.pack("<Q",c["nonce"])).hexdigest(); assert proof==c["preuve_travail_sha256"]
print("OK",proof)
