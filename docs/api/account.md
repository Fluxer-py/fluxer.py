---
icon: lucide/user-cog
---

# Account and application

Application info, plus the account-level models Fluxer exposes to user sessions.

## Application

!!! note
    fluxer.py has no method that fetches `AppInfo` yet. For
    [`Bot.is_owner()`][fluxer.ext.commands.Bot.is_owner], pass `owner_id` or
    `owner_ids` when you create the bot.

::: fluxer.fluxer_models.AppInfo

::: fluxer.fluxer_models.Team

## Account

::: fluxer.fluxer_models.UserSettings

::: fluxer.fluxer_models.UserConnection

::: fluxer.fluxer_models.AuthSession

::: fluxer.fluxer_models.AuthorizedIP

::: fluxer.fluxer_models.MFAState

::: fluxer.fluxer_models.WebAuthnCredential

::: fluxer.fluxer_models.DataHarvest

::: fluxer.fluxer_models.ReadState

::: fluxer.fluxer_models.SlowmodeState

## Favourites and packs

::: fluxer.fluxer_models.FavoriteMeme

::: fluxer.fluxer_models.FavoriteGif

::: fluxer.fluxer_models.PackSummary

::: fluxer.fluxer_models.PackDashboard

::: fluxer.fluxer_models.PackDashboardSection

::: fluxer.fluxer_models.Theme
