from django.urls import path

from .world_events.api_views import world_events_state
from . import mob_views, nakama_combat_views, nakama_resource_views, npc_views, quest_views, views, wallet_views, npc_shop_trade_views, crafting_views, trade_views, world_time_views, pvp_views, party_views
from . import rift_views, nakama_rift_views
from django.urls import include, path

app_name = "rpg"

urlpatterns = [
    path("", views.index, name="index"),

    # Nakama auth bridge
    path("api/nakama-auth/", views.nakama_auth, name="nakama_auth"),

    # RPG2 world time API
    path("api/world-time/", world_time_views.world_time_state, name="world_time_state"),
    path("api/world-events/", world_events_state, name="world_events_state"),

    # RPG2 character / inventory API
    path("api/character/me/", views.character_me, name="character_me"),
    path("api/character/appearances/", views.character_appearances, name="character_appearances"),
    path("api/character/select-appearance/", views.select_character_appearance, name="select_character_appearance"),
    path("api/character/stats/", views.character_stats, name="character_stats"),
    path("api/status-effects/catalog/", views.status_effect_catalog, name="status_effect_catalog"),
    path("api/character/status-effects/", views.character_status_effects, name="character_status_effects"),
    path("api/character/dev-apply-status-effect/", views.dev_apply_status_effect, name="dev_apply_status_effect"),
    path("api/character/spend-stat-point/", views.spend_stat_point, name="spend_stat_point"),
    path("api/character/spend-profession-point/", views.spend_profession_point, name="spend_profession_point"),
    path("api/character/dev-change-stats/", views.character_stats_dev_change, name="character_stats_dev_change"),
    path("api/character/equip/", views.equip_item, name="equip_item"),
    path("api/character/unequip/", views.unequip_item, name="unequip_item"),
    path("api/character/move-item/", views.move_item, name="move_item"),
    path("api/character/use-item/", views.use_item, name="use_item"),
    path("api/character/dev-add-item/", views.dev_add_item, name="dev_add_item"),
    path("api/character/drop-item/", views.drop_item, name="drop_item"),
    path("api/character/delete-item/", views.delete_item, name="delete_item"),

    path("api/character/socket-insert-gem/", views.socket_insert_gem, name="socket_insert_gem"),
    path("api/character/socket-extract-gem/", views.socket_extract_gem, name="socket_extract_gem"),
    path("api/character/socket-unlock/", views.socket_unlock, name="socket_unlock"),


    # RPG2 party / group API
    path("api/party/state/", party_views.party_state, name="rpg_party_state"),
    path("api/party/create/", party_views.party_create, name="rpg_party_create"),
    path("api/party/invite/", party_views.party_invite, name="rpg_party_invite"),
    path("api/party/invites/<int:invite_id>/accept/", party_views.party_accept, name="rpg_party_accept"),
    path("api/party/invites/<int:invite_id>/decline/", party_views.party_decline, name="rpg_party_decline"),
    path("api/party/leave/", party_views.party_leave, name="rpg_party_leave"),
    path("api/party/kick/", party_views.party_kick, name="rpg_party_kick"),
    path("api/party/disable-pvp/", party_views.party_disable_pvp, name="rpg_party_disable_pvp"),

    # RPG2 open-world PvP API
    path("api/pvp/state/", pvp_views.pvp_state, name="pvp_state"),
    path("api/pvp/toggle/", pvp_views.pvp_toggle, name="pvp_toggle"),
    path("api/pvp/can-attack/", pvp_views.pvp_can_attack, name="pvp_can_attack"),
    path("api/pvp/record-kill/", pvp_views.pvp_record_kill, name="pvp_record_kill"),

    # RPG2 world drops API. Можно оставить для debug/dev.
    # В боевой dynamic-схеме pickup лучше делать через Nakama -> nakama_pickup_world_drop.
    path("api/world-drops/list/", views.list_world_drops, name="list_world_drops"),
    path("api/world-drops/pickup/", views.pickup_world_drop, name="pickup_world_drop"),

    # RPG2 mobs on map API. Debug/dev endpoint для просмотра спавнов с клиента.
    # Основной источник мобов для боевой карты — Nakama world-bootstrap.
    path("api/mobs/spawns/", mob_views.list_mob_spawns, name="list_mob_spawns"),

    # RPG2 NPC / dialogues API
    path("api/npcs/", npc_views.list_npcs, name="list_npcs"),
    path("api/npcs/interact/", npc_views.npc_interact, name="npc_interact"),
    path("api/npcs/<int:spawn_id>/shop/", npc_views.npc_shop, name="npc_shop"),
    path("api/dialogues/start/", npc_views.dialogue_start, name="dialogue_start"),
    path("api/dialogues/choice/", npc_views.dialogue_choice, name="dialogue_choice"),
    path("api/dialogues/editor/export/", npc_views.dialogue_editor_export, name="dialogue_editor_export"),

    # RPG2 quests API
    path("api/quests/me/", quest_views.quests_me, name="quests_me"),
    path("api/quests/detail/", quest_views.quest_detail, name="quest_detail"),
    path("api/quests/start/", quest_views.quest_start, name="quest_start"),
    path("api/quests/finish/", quest_views.quest_finish, name="quest_finish"),
    path("api/quests/abandon/", quest_views.quest_abandon, name="quest_abandon"),
    path("api/npcs/<int:spawn_id>/quests/", quest_views.npc_quests, name="npc_quests"),

    # RPG2 Nakama dynamic world bridge
    path("api/nakama/world-ticket/", nakama_combat_views.create_world_ticket, name="nakama_world_ticket"),
    path("api/nakama/world-bootstrap/", nakama_combat_views.nakama_world_bootstrap, name="nakama_world_bootstrap"),
    path("api/nakama/character-bootstrap/", nakama_combat_views.nakama_character_bootstrap, name="nakama_character_bootstrap"),
    path("api/nakama/character-resource-delta/", nakama_resource_views.nakama_character_resource_delta, name="nakama_character_resource_delta"),
    path("api/nakama/pvp-toggle/", pvp_views.nakama_pvp_toggle, name="nakama_pvp_toggle"),
    path("api/nakama/pvp-can-attack/", pvp_views.nakama_pvp_can_attack, name="nakama_pvp_can_attack"),
    path("api/nakama/pvp-combat-lock/", pvp_views.nakama_pvp_combat_lock, name="nakama_pvp_combat_lock"),
    path("api/nakama/pvp-kill/", pvp_views.nakama_pvp_kill, name="nakama_pvp_kill"),

    # RPG2 Nakama resources bridge
    path("api/nakama/resources-bootstrap/", nakama_resource_views.nakama_resources_bootstrap, name="nakama_resources_bootstrap"),
    path("api/nakama/resource-gather/", nakama_resource_views.nakama_resource_gather, name="nakama_resource_gather"),

    path("api/nakama/mob-killed/", nakama_combat_views.nakama_mob_killed, name="nakama_mob_killed"),
    path("api/nakama/world-drop-pickup/", nakama_combat_views.nakama_pickup_world_drop, name="nakama_world_drop_pickup"),

    path("api/wallet/", wallet_views.wallet_me, name="wallet_me"),

    path("api/crafting/stations/", crafting_views.crafting_stations, name="crafting_stations"),
    path("api/crafting/recipes/", crafting_views.crafting_recipes, name="crafting_recipes"),
    path("api/nakama/crafting-bootstrap/", crafting_views.nakama_crafting_bootstrap, name="nakama_crafting_bootstrap"),
    path("api/nakama/craft-item/", crafting_views.nakama_craft_item, name="nakama_craft_item"),

    path(
    "api/npcs/<int:spawn_id>/shop/",
    npc_shop_trade_views.npc_shop_detail,
    name="npc_shop_detail",
    ),

    path(
    "api/npcs/shop/buy/",
    npc_shop_trade_views.npc_shop_buy,
    name="npc_shop_buy",
    ),

    path(
    "api/npcs/shop/sell/",
    npc_shop_trade_views.npc_shop_sell,
    name="npc_shop_sell",
    ),

    path(
    "api/npcs/shop/sell-many/",
    npc_shop_trade_views.npc_shop_sell_many,
    name="npc_shop_sell_many",
    ),

    path(
    "api/npcs/shop/sellable/",
    npc_shop_trade_views.npc_shop_sellable,
    name="npc_shop_sellable",
    ),

    path("api/trades/", trade_views.trade_list, name="rpg_trade_list"),
    path("api/trades/create/", trade_views.trade_create, name="rpg_trade_create"),
    path("api/trades/<int:trade_id>/", trade_views.trade_detail, name="rpg_trade_detail"),
    path("api/trades/<int:trade_id>/accept/", trade_views.trade_accept, name="rpg_trade_accept"),
    path("api/trades/<int:trade_id>/cancel/", trade_views.trade_cancel, name="rpg_trade_cancel"),
    path("api/trades/<int:trade_id>/add-item/", trade_views.trade_add_item, name="rpg_trade_add_item"),
    path("api/trades/<int:trade_id>/remove-item/", trade_views.trade_remove_item, name="rpg_trade_remove_item"),
    path("api/trades/<int:trade_id>/set-currency/", trade_views.trade_set_currency, name="rpg_trade_set_currency"),
    path("api/trades/<int:trade_id>/ready/", trade_views.trade_ready, name="rpg_trade_ready"),
    path("api/trades/<int:trade_id>/confirm/", trade_views.trade_confirm, name="rpg_trade_confirm"),


    path("wiki/", include("rpg.knowledge.urls")),

    # RPG2 rifts API
    path("api/rifts/active/", rift_views.active_rifts, name="rpg_rifts_active"),
    path("api/rifts/enter/", rift_views.rift_enter, name="rpg_rift_enter"),

    # RPG2 Nakama rifts bridge
    path("api/nakama/rifts-state/", nakama_rift_views.nakama_rifts_state, name="nakama_rifts_state"),
    path("api/nakama/rift-bootstrap/", nakama_rift_views.nakama_rift_bootstrap, name="nakama_rift_bootstrap"),
    path("api/nakama/rift-character-bootstrap/", nakama_rift_views.nakama_rift_character_bootstrap, name="nakama_rift_character_bootstrap"),
    path("api/nakama/rift-started/", nakama_rift_views.nakama_rift_started, name="nakama_rift_started"),
    path("api/nakama/rift-room-complete/", nakama_rift_views.nakama_rift_room_complete, name="nakama_rift_room_complete"),
    path("api/nakama/rift-complete/", nakama_rift_views.nakama_rift_complete, name="nakama_rift_complete"),
    path("api/nakama/rift-failed/", nakama_rift_views.nakama_rift_failed, name="nakama_rift_failed"),
]
