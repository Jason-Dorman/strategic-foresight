"""The hardened HTTP client every source adapter fetches through (spec 15; ADR-0008).

* ``destinations``: the fetch policy, URL checks and the public-address rule (no I/O).
* ``ports``: what the client needs from DNS and from the wire.
* ``resolver``: system DNS resolution.
* ``transport``: one HTTPS exchange on a connection pinned to a checked address.
* ``rate_limit``: per-source request spacing.
* ``client``: :class:`~foresight_engine.evidence.adapters.http.client.HardenedHttpClient`,
  which puts them together and follows redirects.
"""
