"""Public data APIs Optimus can read on its own (exchange rates, weather, statistics, papers, ...).

`catalog` lists every adapter with its status, `router` picks the ones a question needs and
`core.ApiHub` runs them through one allowlisted HTTP client with caching and rate limits.
"""
