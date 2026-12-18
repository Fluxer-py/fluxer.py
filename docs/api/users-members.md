---
icon: lucide/users
---

# Users and members

A [`User`][fluxer.User] is a Fluxer account. A [`GuildMember`][fluxer.GuildMember] is a user inside one guild, with roles, a nickname and a timeout. Its permissions come from
[`Channel.permissions_for`][fluxer.Channel.permissions_for].

See also: [Guilds and members](../guide/guilds-members.md) in the guide.

!!! info "Aliases"
    `Member` (in `fluxer.member`) is an alias of `GuildMember`. `ClientUser` and `BaseUser`
    (in `fluxer.user`) are aliases of `User`, and `Profile` of `UserProfile`.

::: fluxer.User

::: fluxer.GuildMember

::: fluxer.UserProfile

::: fluxer.models.profile.GuildMemberProfile

::: fluxer.models.profile.MutualGuild

::: fluxer.models.user.PendingBulkMessageDeletion

::: fluxer.fluxer_models.Relationship
