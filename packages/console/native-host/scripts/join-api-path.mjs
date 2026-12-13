/**
 * Join a native API base with a request path without dropping a path prefix.
 * Leading-slash paths must not replace `/native-api` (WHATWG URL resolution).
 */
export function joinApiPath(base, path) {
  const rawPath = path.startsWith("/") ? path : `/${path}`;
  if (/^https?:\/\//i.test(base)) {
    const url = new URL(base);
    const prefix = url.pathname.replace(/\/+$/, "");
    if (prefix && (rawPath === prefix || rawPath.startsWith(`${prefix}/`))) {
      url.pathname = rawPath;
    } else {
      url.pathname = `${prefix}${rawPath}`;
    }
    url.search = "";
    url.hash = "";
    return url.pathname + url.search;
  }
  const prefix = String(base || "").replace(/\/+$/, "");
  if (prefix && (rawPath === prefix || rawPath.startsWith(`${prefix}/`))) {
    return rawPath;
  }
  return `${prefix}${rawPath}`;
}
