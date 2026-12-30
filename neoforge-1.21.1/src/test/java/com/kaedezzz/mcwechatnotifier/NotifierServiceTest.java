package com.kaedezzz.mcwechatnotifier;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.AtomicLong;

import static org.junit.jupiter.api.Assertions.*;

class NotifierServiceTest {

    private static NotifierSettings baseSettings(String wecomUrl) {
        return new NotifierSettings(
                "DatHost 模组服",
                "Asia/Shanghai",
                true,
                false,
                false,
                false,
                30,
                List.of("bot_.*"),
                true,
                wecomUrl,
                "markdown",
                false,
                List.of(),
                false,
                "",
                "",
                "markdown",
                false,
                "",
                5,
                2,
                0
        );
    }

    @Test
    void formatsJoinMessageWithBeijingTimeAndSortedPlayers() {
        // 2026-12-30T10:00:00Z -> 2026-12-30 18:00:00 in Asia/Shanghai
        NotifierService service = new NotifierService(
                HttpClient.newHttpClient(),
                () -> 1000L,
                () -> Instant.parse("2026-12-30T10:00:00Z")
        );
        try {
            NotifierSettings settings = baseSettings("https://example.invalid/hook");
            NotificationMessage msg = service.buildJoinMessage(
                    settings, "Steve", List.of("Steve", "Alex"));

            assertEquals("🟢 Steve 上线了｜在线2人：Alex、Steve", msg.title());
            assertTrue(msg.markdown().contains("2026-12-30 18:00:00"));
            assertTrue(msg.markdown().contains("2 人（Alex、Steve）"));
            assertTrue(msg.plainText().contains("Steve"));

            assertEquals(
                    "在线5人：A、B、C、D等",
                    NotifierService.formatCompactOnlineTitleSuffix(List.of("E", "D", "C", "B", "A"))
            );
            assertEquals("在线0人", NotifierService.formatCompactOnlineTitleSuffix(List.of()));
        } finally {
            service.shutdown();
        }
    }

    @Test
    void switchesToTextPayloadWhenMentionAllIsEnabled() {
        NotifierService service = new NotifierService();
        try {
            NotifierSettings settings = new NotifierSettings(
                    "测试服", "Asia/Shanghai", true, false, false, false, 30, List.of(),
                    true, "https://example.invalid/hook", "markdown", true, List.of(),
                    false, "", "", "markdown", false, "", 5, 1, 0
            );
            NotificationMessage msg = new NotificationMessage("T", "**md**", "plain");
            Map<String, Object> payload = service.buildWeComPayload(settings, msg);

            assertEquals("text", payload.get("msgtype"));
            @SuppressWarnings("unchecked")
            Map<String, Object> textBody = (Map<String, Object>) payload.get("text");
            assertEquals("plain", textBody.get("content"));
            assertEquals(List.of("@all"), textBody.get("mentioned_list"));
        } finally {
            service.shutdown();
        }
    }

    @Test
    void enforcesCooldownAndIgnorePatterns() {
        AtomicLong monoMs = new AtomicLong(100_000L);
        NotifierService service = new NotifierService(
                HttpClient.newHttpClient(),
                monoMs::get,
                () -> Instant.parse("2026-12-30T10:00:00Z")
        );
        try {
            // Keep wecomEnabled=false so sendAsync does not hit network during pure unit check.
            NotifierSettings settings = new NotifierSettings(
                    "测试服", "Asia/Shanghai", true, false, false, false, 30, List.of("bot_.*"),
                    false, "", "markdown", false, List.of(),
                    false, "", "", "markdown", false, "", 5, 1, 0
            );

            assertFalse(service.handlePlayerJoin(settings, "bot_farm", List.of("bot_farm")));
            assertTrue(service.handlePlayerJoin(settings, "Steve", List.of("Steve")));

            // Rejoin after 10s -> blocked by 30s cooldown.
            monoMs.addAndGet(10_000L);
            assertFalse(service.handlePlayerJoin(settings, "Steve", List.of("Steve")));

            // Rejoin after 31s -> allowed again.
            monoMs.addAndGet(21_000L);
            assertTrue(service.handlePlayerJoin(settings, "Steve", List.of("Steve")));
        } finally {
            service.shutdown();
        }
    }

    @Test
    void deliversToMockWeComServerWithRetryAndDetectsApiErrors() throws Exception {
        Queue<int[]> statusQueue = new ConcurrentLinkedQueue<>();
        Queue<String> bodyQueue = new ConcurrentLinkedQueue<>();
        List<JsonObject> received = new ArrayList<>();

        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/webhook", exchange -> {
            byte[] reqBytes = exchange.getRequestBody().readAllBytes();
            received.add(JsonParser.parseString(new String(reqBytes, StandardCharsets.UTF_8)).getAsJsonObject());
            int status = statusQueue.isEmpty() ? 200 : statusQueue.poll()[0];
            String respBody = bodyQueue.isEmpty() ? "{\"errcode\":0,\"errmsg\":\"ok\"}" : bodyQueue.poll();
            byte[] respBytes = respBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, respBytes.length);
            exchange.getResponseBody().write(respBytes);
            exchange.close();
        });
        server.start();

        NotifierService service = new NotifierService();
        try {
            String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/webhook";
            NotifierSettings settings = baseSettings(url);

            // First attempt returns HTTP 500, second returns errcode=0 -> succeeds via retry.
            statusQueue.add(new int[]{500});
            bodyQueue.add("{\"errcode\":-1,\"errmsg\":\"temporary\"}");
            statusQueue.add(new int[]{200});
            bodyQueue.add("{\"errcode\":0,\"errmsg\":\"ok\"}");

            NotificationMessage msg = service.buildJoinMessage(settings, "Kaede", List.of("Kaede"));
            List<String> channels = service.sendSync(settings, msg);
            assertEquals(List.of("wecom"), channels);
            assertEquals(2, received.size());
            assertEquals("markdown", received.get(1).get("msgtype").getAsString());

            // Non-zero WeCom errcode on HTTP 200 must fail.
            statusQueue.add(new int[]{200});
            bodyQueue.add("{\"errcode\":93000,\"errmsg\":\"invalid key\"}");
            statusQueue.add(new int[]{200});
            bodyQueue.add("{\"errcode\":93000,\"errmsg\":\"invalid key\"}");
            assertThrows(IOException.class, () -> service.sendSync(settings, msg));
        } finally {
            service.shutdown();
            server.stop(0);
        }
    }
}
