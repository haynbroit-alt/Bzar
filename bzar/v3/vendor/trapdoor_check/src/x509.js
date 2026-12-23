// Minimal X.509 reader: only the fields the readiness report needs.
// It does NOT validate the chain, the signature, the dates or the host name.

import { hex } from './tls/bytes.js';

// quantum: 'shor' = breakable by Shor's algorithm on a cryptanalytically relevant quantum
// computer (NIST IR 8547, sec. 2.1.1); 'pq' = NIST post-quantum signature standard.
const OIDS = {
  '1.2.840.113549.1.1.1': { name: 'RSA', family: 'RSA', quantum: 'shor' },
  '1.2.840.113549.1.1.5': { name: 'sha1WithRSAEncryption', family: 'RSA', quantum: 'shor' },
  '1.2.840.113549.1.1.10': { name: 'RSASSA-PSS', family: 'RSA', quantum: 'shor' },
  '1.2.840.113549.1.1.11': { name: 'sha256WithRSAEncryption', family: 'RSA', quantum: 'shor' },
  '1.2.840.113549.1.1.12': { name: 'sha384WithRSAEncryption', family: 'RSA', quantum: 'shor' },
  '1.2.840.113549.1.1.13': { name: 'sha512WithRSAEncryption', family: 'RSA', quantum: 'shor' },
  '1.2.840.10045.2.1': { name: 'EC', family: 'ECDSA', quantum: 'shor' },
  '1.2.840.10045.4.1': { name: 'ecdsa-with-SHA1', family: 'ECDSA', quantum: 'shor' },
  '1.2.840.10045.4.3.2': { name: 'ecdsa-with-SHA256', family: 'ECDSA', quantum: 'shor' },
  '1.2.840.10045.4.3.3': { name: 'ecdsa-with-SHA384', family: 'ECDSA', quantum: 'shor' },
  '1.2.840.10045.4.3.4': { name: 'ecdsa-with-SHA512', family: 'ECDSA', quantum: 'shor' },
  '1.3.101.112': { name: 'Ed25519', family: 'EdDSA', quantum: 'shor' },
  '1.3.101.113': { name: 'Ed448', family: 'EdDSA', quantum: 'shor' },
  '2.16.840.1.101.3.4.3.17': { name: 'ML-DSA-44', family: 'ML-DSA', quantum: 'pq' },
  '2.16.840.1.101.3.4.3.18': { name: 'ML-DSA-65', family: 'ML-DSA', quantum: 'pq' },
  '2.16.840.1.101.3.4.3.19': { name: 'ML-DSA-87', family: 'ML-DSA', quantum: 'pq' },
};
// SLH-DSA parameter sets: 2.16.840.1.101.3.4.3.20 .. .31 (NIST CSOR, FIPS 205).
const SLH = ['SHA2-128s', 'SHA2-128f', 'SHA2-192s', 'SHA2-192f', 'SHA2-256s', 'SHA2-256f',
  'SHAKE-128s', 'SHAKE-128f', 'SHAKE-192s', 'SHAKE-192f', 'SHAKE-256s', 'SHAKE-256f'];
SLH.forEach((p, i) => { OIDS[`2.16.840.1.101.3.4.3.${20 + i}`] = { name: `SLH-DSA-${p}`, family: 'SLH-DSA', quantum: 'pq' }; });

const CURVES = {
  '1.2.840.10045.3.1.7': 'P-256',
  '1.3.132.0.34': 'P-384',
  '1.3.132.0.35': 'P-521',
};

export function oidInfo(oid) {
  return OIDS[oid] || { name: oid, family: 'unknown', quantum: null };
}

function tlv(buf, o) {
  if (o + 2 > buf.length) throw new Error('DER truncated');
  const tag = buf[o];
  let len = buf[o + 1];
  let hl = 2;
  if (len & 0x80) {
    const n = len & 0x7f;
    if (n === 0 || n > 4) throw new Error('DER length not supported');
    len = 0;
    for (let i = 0; i < n; i++) len = (len << 8) | buf[o + 2 + i];
    hl = 2 + n;
  }
  if (o + hl + len > buf.length) throw new Error('DER truncated');
  return { tag, start: o + hl, end: o + hl + len, next: o + hl + len, raw: buf.subarray(o, o + hl + len) };
}
function children(buf, node) {
  const out = [];
  let o = node.start;
  while (o < node.end) { const c = tlv(buf, o); out.push(c); o = c.next; }
  return out;
}
function oid(buf, node) {
  const b = buf.subarray(node.start, node.end);
  const parts = [Math.floor(b[0] / 40), b[0] % 40];
  let v = 0;
  for (let i = 1; i < b.length; i++) {
    v = v * 128 + (b[i] & 0x7f);
    if (!(b[i] & 0x80)) { parts.push(v); v = 0; }
  }
  return parts.join('.');
}
function text(buf, node) { return new TextDecoder().decode(buf.subarray(node.start, node.end)); }
function time(buf, node) {
  const s = text(buf, node);
  let y, rest;
  if (node.tag === 0x17) { y = +s.slice(0, 2); y += y < 50 ? 2000 : 1900; rest = s.slice(2); }
  else { y = +s.slice(0, 4); rest = s.slice(4); }
  return `${y}-${rest.slice(0, 2)}-${rest.slice(2, 4)}T${rest.slice(4, 6)}:${rest.slice(6, 8)}:${rest.slice(8, 10)}Z`;
}
function name(buf, node) {
  const out = {};
  const key = { '2.5.4.3': 'CN', '2.5.4.10': 'O', '2.5.4.6': 'C' };
  for (const rdn of children(buf, node)) for (const atv of children(buf, rdn)) {
    const [t, v] = children(buf, atv);
    const k = key[oid(buf, t)];
    if (k && !out[k]) out[k] = text(buf, v);
  }
  return out;
}

export function parseCertificate(der) {
  const cert = tlv(der, 0);
  const [tbs, sigAlg] = children(der, cert);
  const f = children(der, tbs);
  let i = 0;
  if (f[0].tag === 0xa0) i = 1; // explicit version
  const serial = f[i], issuer = f[i + 2], validity = f[i + 3], subject = f[i + 4], spki = f[i + 5];
  const [nb, na] = children(der, validity);
  const [spkiAlg, spkiKey] = children(der, spki);
  const algParts = children(der, spkiAlg);
  const keyOid = oid(der, algParts[0]);
  const keyInfo = oidInfo(keyOid);
  const key = { oid: keyOid, algorithm: keyInfo.name, family: keyInfo.family, quantum: keyInfo.quantum };
  if (keyOid === '1.2.840.10045.2.1' && algParts[1] && algParts[1].tag === 0x06) {
    const c = oid(der, algParts[1]);
    key.curve = CURVES[c] || c;
    key.algorithm = `ECDSA ${key.curve}`;
  }
  if (keyOid === '1.2.840.113549.1.1.1') {
    // BIT STRING -> SEQUENCE { modulus INTEGER, exponent INTEGER }
    const seq = tlv(der, spkiKey.start + 1);
    const mod = children(der, seq)[0];
    let bytes = mod.end - mod.start;
    let o = mod.start;
    while (bytes > 0 && der[o] === 0) { o++; bytes--; }
    let bits = bytes * 8;
    for (let m = 0x80; m && !(der[o] & m); m >>= 1) bits--;
    key.bits = bits;
    key.algorithm = `RSA ${bits}`;
  }
  const sigOid = oid(der, children(der, sigAlg)[0]);
  const sigInfo = oidInfo(sigOid);
  const out = {
    subject: name(der, subject),
    issuer: name(der, issuer),
    notBefore: time(der, nb),
    notAfter: time(der, na),
    serial: hex(der.subarray(serial.start, serial.end)),
    publicKey: key,
    signature: { oid: sigOid, algorithm: sigInfo.name, family: sigInfo.family, quantum: sigInfo.quantum },
    selfIssued: der.subarray(issuer.start, issuer.end).join() === der.subarray(subject.start, subject.end).join(),
    derBytes: der.length,
  };
  // subjectAltName dNSNames, for display only.
  const extsWrap = f.find((n) => n.tag === 0xa3);
  if (extsWrap) {
    try {
      for (const e of children(der, children(der, extsWrap)[0])) {
        const parts = children(der, e);
        if (oid(der, parts[0]) !== '2.5.29.17') continue;
        const octets = parts[parts.length - 1];
        const names = children(der, tlv(der, octets.start)).filter((n) => n.tag === 0x82).map((n) => text(der, n));
        out.dnsNames = names.slice(0, 5);
        out.dnsNameCount = names.length;
      }
    } catch { /* display only */ }
  }
  return out;
}