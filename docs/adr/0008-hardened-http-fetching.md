# ADR-0008 — Hardened HTTP fetching on the standard library, pinned to checked addresses

- **Status:** Accepted (2026-12-02). An engineering decision inside the S05 scope the PO
  agreed. It is flagged to the PO in the S05 report.
- **Deciders:** Claude (PO informed)
- **Spec references:** §5.2 (rate limit), §5.4 (remote content is untrusted), §15 ("SSRF /
  fetching"), §16
- **Related:** ADR-0002 (toolchain, which listed `httpx`), ADR-0007

## Context

Spec §15 asks for a source allowlist, blocking of private and link-local destinations,
verification of redirects and DNS resolution, and request size and time limits. The hard part
is DNS rebinding: if the client checks a host's address and then resolves the name again to
connect, the second answer can point somewhere private. The defence is to connect to exactly
the address that was checked, while TLS still verifies the certificate for the host name.

ADR-0002 named `httpx` as the HTTP library. Pinning the connection in `httpx` means replacing
its connection backend through `httpcore` interfaces, and it reads proxy settings from the
environment by default. The standard library's `http.client` lets a subclass open the socket
itself, never reads proxy settings, and never decompresses.

## Decision

One `HardenedHttpClient` per source, in `evidence.adapters.http`, implements the domain port
`evidence.fetching.HttpClient`. For the first request and every redirect:

```mermaid
sequenceDiagram
    participant A as Adapter
    participant C as HardenedHttpClient
    participant R as Resolver (DNS)
    participant T as Transport (pinned)
    participant S as Source host
    A->>C: get(url)
    C->>C: URL rules: https, no credentials, port 443, host on allowlist, no IP literal
    C->>C: wait for the source's rate limit
    C->>R: resolve(host)
    R-->>C: addresses
    C->>C: every address public? (else refuse)
    C->>T: send(host, first address, target, limits)
    T->>S: TCP to that address; TLS with SNI = host, certificate checked for host
    S-->>T: response (size-limited, time-limited)
    T-->>C: status, headers, body
    C->>C: refuse a compressed body
    alt 301/302/303/307/308 with Location
        C->>C: same checks for the new URL (caller headers dropped off the first host)
    else final
        C-->>A: HttpResponse
    end
```

- **HTTPS only, port 443, exact host allowlist** from the source's `allowed_hosts`. No IP
  literals, user info, non-ASCII or whitespace in URLs. Error messages never include the URL,
  whose query may hold an API key.
- **Every resolved address must be public.** Refused: private, loopback, link-local, shared
  (CGNAT), reserved, documentation, unspecified, multicast; IPv6 site-local, IPv4-compatible
  and IPv4-translated (SIIT) addresses; and IPv6 forms embedding a refused IPv4 address
  (IPv4-mapped, 6to4, Teredo, NAT64). An embedded IPv4 address is judged first, so a public
  host reached through DNS64 still works. One private answer among public ones refuses the
  fetch. A URL or redirect target that can't even be parsed is a refusal, never an error that
  fails the sync.
- **Pinning:** the transport connects to the checked address and never resolves the name. TLS
  uses the system trust store, verifies the certificate and host name, and requires TLS 1.2+.
- **Limits:** a body limit (default 20 MiB), checked against `Content-Length` before reading and
  while reading; connect and per-read timeouts; and a hard total time limit across redirects,
  enforced by a watchdog thread that shuts the socket down. A per-read timeout alone can't stop a
  server dripping one byte at a time. A body cut short of its declared length, or by the time
  limit, is a failure, never returned as content. Completeness uses `http.client`'s own
  framing state (the bytes it still expected), not a second parse of `Content-Length`, so the
  two can't disagree (RFC 9112 6.3: no body on 204 and 304, chunked framing when the transfer
  coding is `chunked`). An invalid `Content-Length` is a failure rather than a cue to read to
  the end of the connection, and TLS is wrapped with `suppress_ragged_eofs=False`, so a
  connection closed without `close_notify` can't pass a cut-off body as complete.
- **No decompression:** the client always sends `Accept-Encoding: identity` and refuses a
  compressed body, so a small response can't expand without bound.
- **Redirects:** at most five, each checked like the first request. Headers the caller passes go
  only to the first host. The client sets `Host`, `User-Agent` (a generic `foresight-engine/0.1`,
  no operator identity), `Accept-Encoding` and `Connection`, and refuses callers that try to.
- **Rate limit:** request starts are spaced evenly at the source's `rate_limit_per_minute`,
  redirects included, on an injected monotonic clock and sleeper.
- **Errors:** a refusal (`FetchRefusedError`) quarantines the item; a transit failure
  (`FetchFailedError`, including timeouts) fails the sync so it can be retried.
- Only `resolver.py` and `transport.py` may use `socket`, `ssl` and `http.client` (TID251
  per-file ignores). The rules live in modules without those exemptions, and are unit-tested
  without a network.

## Consequences

- No new runtime dependency. ADR-0002's `httpx` entry is not used for fetching.
- HTTP/1.1 only, one connection per request (`Connection: close`). That suits official APIs and
  feeds fetched a few times a day.
- DNS lookups use the system resolver and have no timeout of their own.
- A source served from a non-443 port, plain HTTP, or an IP address can't be added without
  changing this policy. That would be a reviewed change to this ADR.

## Alternatives considered

- **`httpx` with a custom transport:** works, but pinning goes through `httpcore` internals, and
  proxy and decompression defaults must each be turned off.
- **Resolve, check, then let the library resolve again:** open to DNS rebinding.
- **An egress proxy that enforces the policy:** stronger isolation, but more infrastructure than
  a local single-operator tool needs now. Reconsider when hosting (Q-07).

## Revisit when

A source needs HTTP/2, connection reuse at volume, a non-standard port, or the system is hosted
where an egress proxy is available (Q-07).
