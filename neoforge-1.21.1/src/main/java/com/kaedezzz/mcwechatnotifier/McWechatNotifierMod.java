package com.kaedezzz.mcwechatnotifier;

import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.logging.LogUtils;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.ModContainer;
import net.neoforged.fml.common.Mod;
import net.neoforged.fml.config.ModConfig;
import net.neoforged.fml.event.config.ModConfigEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.common.util.FakePlayer;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.server.ServerStoppingEvent;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

/**
 * Main entrypoint for the server-side NeoForge 1.21.1 WeCom / WeChat player login notifier mod.
 */
@Mod(McWechatNotifierMod.MOD_ID)
public class McWechatNotifierMod {
    public static final String MOD_ID = "mc_wechat_notifier";
    private static final Logger LOGGER = LogUtils.getLogger();

    private final NotifierService notifierService = new NotifierService();

    public McWechatNotifierMod(IEventBus modEventBus, ModContainer modContainer) {
        modContainer.registerConfig(ModConfig.Type.COMMON, ModConfigHolder.SPEC);
        modEventBus.addListener(this::onConfigLoading);
        modEventBus.addListener(this::onConfigReloading);
        NeoForge.EVENT_BUS.register(this);
        LOGGER.info("MC WeChat Notifier (NeoForge 1.21.1) initialized.");
    }

    private void onConfigLoading(ModConfigEvent.Loading event) {
        if (event.getConfig().getSpec() == ModConfigHolder.SPEC) {
            NotifierSettings settings = ModConfigHolder.snapshot();
            if (!settings.hasAnyConfiguredChannel()) {
                LOGGER.warn("MC WeChat Notifier: 请编辑 config/mc_wechat_notifier-common.toml 填入企业微信群机器人 webhookUrl。");
            } else {
                LOGGER.info("MC WeChat Notifier 配置已加载 | 服务器={} | 时区={}",
                        settings.serverName(), settings.timezone());
            }
        }
    }

    private void onConfigReloading(ModConfigEvent.Reloading event) {
        if (event.getConfig().getSpec() == ModConfigHolder.SPEC) {
            NotifierSettings settings = ModConfigHolder.snapshot();
            LOGGER.info("MC WeChat Notifier 配置已热重载 | 服务器={} | 企业微信已配置={}",
                    settings.serverName(), settings.isWeComConfigured());
        }
    }

    @SubscribeEvent
    public void onServerStarted(ServerStartedEvent event) {
        notifierService.handleServerStarted(ModConfigHolder.snapshot());
    }

    @SubscribeEvent
    public void onServerStopping(ServerStoppingEvent event) {
        notifierService.handleServerStopping(ModConfigHolder.snapshot());
        notifierService.shutdown();
    }

    @SubscribeEvent
    public void onPlayerLoggedIn(PlayerEvent.PlayerLoggedInEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer player) || player instanceof FakePlayer) {
            return;
        }
        MinecraftServer server = player.getServer();
        if (server == null) {
            return;
        }
        NotifierSettings settings = ModConfigHolder.snapshot();
        String playerName = player.getGameProfile().getName();
        List<String> onlineNames = collectRealPlayerNames(server, null, settings);
        if (!onlineNames.contains(playerName) && !notifierService.isIgnoredPlayer(playerName, settings.ignorePlayers())) {
            onlineNames.add(playerName);
        }
        notifierService.handlePlayerJoin(settings, playerName, onlineNames);
    }

    @SubscribeEvent
    public void onPlayerLoggedOut(PlayerEvent.PlayerLoggedOutEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer player) || player instanceof FakePlayer) {
            return;
        }
        MinecraftServer server = player.getServer();
        if (server == null) {
            return;
        }
        NotifierSettings settings = ModConfigHolder.snapshot();
        String playerName = player.getGameProfile().getName();
        // Exclude the disconnecting player since PlayerList still contains them during this event.
        List<String> remainingNames = collectRealPlayerNames(server, player.getUUID(), settings);
        notifierService.handlePlayerLeave(settings, playerName, remainingNames);
    }

    @SubscribeEvent
    public void onRegisterCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(
                Commands.literal("wechatnotify")
                        .requires(source -> source.hasPermission(2))
                        .then(Commands.literal("test")
                                .executes(ctx -> executeTestCommand(ctx.getSource())))
                        .then(Commands.literal("status")
                                .executes(ctx -> executeStatusCommand(ctx.getSource())))
                        .then(Commands.literal("simulate")
                                .then(Commands.argument("player", StringArgumentType.word())
                                        .executes(ctx -> executeSimulateCommand(
                                                ctx.getSource(),
                                                StringArgumentType.getString(ctx, "player")))))
        );
    }

    private int executeTestCommand(CommandSourceStack source) {
        NotifierSettings settings = ModConfigHolder.snapshot();
        List<String> onlineNames = collectRealPlayerNames(source.getServer(), null, settings);
        source.sendSuccess(() -> Component.literal("[MC WeChat Notifier] 正在发送测试通知..."), false);

        CompletableFuture.runAsync(() -> {
            try {
                List<String> channels = notifierService.sendSync(
                        settings, notifierService.buildTestMessage(settings, onlineNames));
                source.getServer().execute(() ->
                        source.sendSuccess(() -> Component.literal(
                                "[MC WeChat Notifier] 测试通知发送成功！已推送渠道: "
                                        + String.join(", ", channels)), false));
            } catch (Exception e) {
                source.getServer().execute(() ->
                        source.sendFailure(Component.literal(
                                "[MC WeChat Notifier] 测试通知发送失败: " + e.getMessage())));
            }
        });
        return 1;
    }

    private int executeSimulateCommand(CommandSourceStack source, String playerName) {
        NotifierSettings settings = ModConfigHolder.snapshot();
        List<String> onlineNames = collectRealPlayerNames(source.getServer(), null, settings);
        if (!onlineNames.contains(playerName)) {
            onlineNames.add(playerName);
        }
        source.sendSuccess(() -> Component.literal(
                "[MC WeChat Notifier] 正在发送玩家 " + playerName + " 的模拟上线通知..."), false);

        CompletableFuture.runAsync(() -> {
            try {
                List<String> channels = notifierService.sendSync(
                        settings, notifierService.buildJoinMessage(settings, playerName, onlineNames));
                source.getServer().execute(() ->
                        source.sendSuccess(() -> Component.literal(
                                "[MC WeChat Notifier] 模拟通知发送成功！渠道: "
                                        + String.join(", ", channels)), false));
            } catch (Exception e) {
                source.getServer().execute(() ->
                        source.sendFailure(Component.literal(
                                "[MC WeChat Notifier] 模拟通知发送失败: " + e.getMessage())));
            }
        });
        return 1;
    }

    private int executeStatusCommand(CommandSourceStack source) {
        NotifierSettings settings = ModConfigHolder.snapshot();
        List<String> onlineNames = collectRealPlayerNames(source.getServer(), null, settings);
        String summary = String.format(
                "[MC WeChat Notifier] 服务器=%s | 时区=%s | 企业微信=%s | PushPlus=%s | 上线提醒=%s | 下线提醒=%s | 当前在线=%s",
                settings.serverName(),
                settings.timezone(),
                settings.isWeComConfigured() ? "已配置" : "未配置",
                settings.isPushPlusConfigured() ? "已配置" : "未启用",
                settings.notifyJoin() ? "开" : "关",
                settings.notifyLeave() ? "开" : "关",
                NotifierService.formatOnlineSummary(onlineNames)
        );
        source.sendSuccess(() -> Component.literal(summary), false);
        return 1;
    }

    private List<String> collectRealPlayerNames(
            MinecraftServer server,
            UUID excludeUuid,
            NotifierSettings settings
    ) {
        List<String> result = new ArrayList<>();
        for (ServerPlayer p : server.getPlayerList().getPlayers()) {
            if (p instanceof FakePlayer) {
                continue;
            }
            if (excludeUuid != null && excludeUuid.equals(p.getUUID())) {
                continue;
            }
            String name = p.getGameProfile().getName();
            if (!notifierService.isIgnoredPlayer(name, settings.ignorePlayers())) {
                result.add(name);
            }
        }
        return result;
    }
}
