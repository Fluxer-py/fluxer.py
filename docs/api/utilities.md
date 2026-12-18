---
icon: lucide/wrench
---

# Utilities

Helper functions from `fluxer.utils`, logging setup, the low-level HTTP client and
the [library version](#version-information).

See also: [Utilities](../guide/utilities.md) in the guide.

::: fluxer.utils.snowflake_to_datetime

::: fluxer.utils.datetime_to_snowflake

::: fluxer.utils.utcnow

::: fluxer.utils.parse_time

::: fluxer.utils.format_dt

::: fluxer.utils.TimestampStyle

::: fluxer.utils.escape_markdown

::: fluxer.utils.remove_markdown

::: fluxer.utils.escape_mentions

::: fluxer.utils.FLUXER_EPOCH

::: fluxer.utils.search_directory

::: fluxer.backoff.ExponentialBackoff

## Iterators

::: fluxer.iterators.ListAsyncIterator

::: fluxer.utils.setup_logging

## Low-level HTTP

!!! warning "Low level"
    These classes talk to the REST API directly and return raw payloads. Most bots
    never need them: the model methods (`channel.send()`, `guild.ban()`, ...) call
    them for you.

::: fluxer.HTTPClient

::: fluxer.http.Route

::: fluxer.http.RateLimiter

## Version information

`fluxer.__version__` is the installed version as a string, such as
`"0.5.0-alpha.7.dev0"`. Development builds end in `.dev0`. There is no
`version_info` tuple.

```py
import fluxer

print(fluxer.__version__)
```
