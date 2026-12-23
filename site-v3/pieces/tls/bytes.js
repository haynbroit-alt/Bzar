// Small byte helpers shared by the TLS engine and the X.509 reader.
export function concat(...parts) {
  let n = 0;
  for (const p of parts) n += p.length;
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
export const u8 = (n) => new Uint8Array([n & 0xff]);
export const u16 = (n) => new Uint8Array([(n >> 8) & 0xff, n & 0xff]);
export const u24 = (n) => new Uint8Array([(n >> 16) & 0xff, (n >> 8) & 0xff, n & 0xff]);
/** Length-prefixed vector: lenBytes is 1, 2 or 3. */
export function vec(lenBytes, body) {
  const len = lenBytes === 1 ? u8(body.length) : lenBytes === 2 ? u16(body.length) : u24(body.length);
  return concat(len, body);
}
export const ascii = (s) => new TextEncoder().encode(s);
export const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
export function fromHex(s) {
  const out = new Uint8Array(s.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(s.substr(i * 2, 2), 16);
  return out;
}
export function equal(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}
export class Reader {
  constructor(buf) { this.b = buf; this.o = 0; }
  get left() { return this.b.length - this.o; }
  need(n) { if (this.left < n) throw new Error(`truncated: need ${n}, have ${this.left}`); }
  u8() { this.need(1); return this.b[this.o++]; }
  u16() { this.need(2); const v = (this.b[this.o] << 8) | this.b[this.o + 1]; this.o += 2; return v; }
  u24() { this.need(3); const v = (this.b[this.o] << 16) | (this.b[this.o + 1] << 8) | this.b[this.o + 2]; this.o += 3; return v; }
  bytes(n) { this.need(n); const v = this.b.subarray(this.o, this.o + n); this.o += n; return v; }
  vec(lenBytes) { const n = lenBytes === 1 ? this.u8() : lenBytes === 2 ? this.u16() : this.u24(); return this.bytes(n); }
}