// Extrait tel quel du script de la page HTML d'origine (lignes 759 et 774 à 779), sans modification du code.
var A58='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
function b58(bytes){var n=0n,i,s='';for(i=0;i<bytes.length;i++)n=n*256n+BigInt(bytes[i]);
  while(n>0n){s=A58[Number(n%58n)]+s;n/=58n}
  for(i=0;i<bytes.length&&bytes[i]===0;i++)s='1'+s;return s}
function unb58(s){var n=0n,i,out=[];for(i=0;i<s.length;i++){var v=A58.indexOf(s[i]);if(v<0)return null;n=n*58n+BigInt(v)}
  while(n>0n){out.unshift(Number(n&255n));n>>=8n}for(i=0;i<s.length&&s[i]==='1';i++)out.unshift(0);return out}
function validAddr(a){if(!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(a))return false;var b=unb58(a);return !!b&&b.length===32}
export { b58, unb58, validAddr };
