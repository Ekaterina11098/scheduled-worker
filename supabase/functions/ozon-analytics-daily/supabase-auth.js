export function serverKey(get) {
 let keys;
 try { keys=JSON.parse(get("SUPABASE_SECRET_KEYS")||"{}"); } catch { keys={}; }
 const preferred=keys&&typeof keys==="object"&&!Array.isArray(keys)
  ? [keys.default,...Object.values(keys)].find(v=>typeof v==="string"&&v.startsWith("sb_secret_")) : undefined;
 return preferred || get("SUPABASE_SERVICE_ROLE_KEY") || "";
}
export function databaseHeaders(key) {
 const headers={apikey:key,"Content-Type":"application/json",Prefer:"return=minimal,resolution=merge-duplicates"};
 if(!key.startsWith("sb_secret_"))headers.Authorization="Bearer "+key;
 return headers;
}

