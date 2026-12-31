package dev.aihints.companion.ui.screenshot

import android.app.Application
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import dev.aihints.companion.anki.BackendStatus
import dev.aihints.companion.ui.AiHintsTheme
import dev.aihints.companion.ui.AppRootContent
import dev.aihints.companion.ui.BatchState
import dev.aihints.companion.ui.LogRow
import dev.aihints.companion.ui.ModelTemplates
import dev.aihints.companion.ui.SchemaKey
import dev.aihints.companion.ui.TemplateState
import dev.aihints.companion.ui.UiState
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(
    application = Application::class,
    sdk = [34],
    qualifiers = "w393dp-h873dp-420dpi",
)
class CompanionScreenshotsTest {
    @get:Rule
    val composeRule = createComposeRule()

    private fun sampleState(): UiState = UiState(
        loading = false,
        bridgeRunning = true,
        bridgePort = 8766,
        backend = BackendStatus(
            backend = "content_provider",
            label = "AnkiDroid ContentProvider",
            available = true,
            reason = "Connected to AnkiDroid 2.26",
            capabilities = setOf("notes", "models", "templates", "search", "write"),
            checkedAt = 1_735_380_000_000L,
        ),
        addonVersion = "11.0.1",
        config = mutableMapOf(
            "ai_provider" to "gemini",
            "models" to mapOf("gemini" to "gemini-2.5-flash"),
            "api_keys" to mapOf(
                "gemini" to "AIzaSy-sample-key-redacted",
                "openai" to "sk-sample-key-redacted",
            ),
            "generate_hints_enabled" to true,
            "auto_show_hints" to false,
            "auto_show_options" to true,
            "options_before_hints" to true,
            "pregen_count" to 3,
        ),
        schema = listOf(
            SchemaKey("generate_hints_enabled", "switch", "General", "Reviewer", "Automatically generate hints when reviewing a new card", true),
            SchemaKey("auto_show_hints", "switch", "General", "Reviewer", "Expand hints automatically on the question side", false),
            SchemaKey("auto_show_options", "switch", "General", "Reviewer", "Expand multiple-choice options automatically", true),
            SchemaKey("options_before_hints", "switch", "General", "Reviewer", "Display options above hints on the card", true),
            SchemaKey("pregen_count", "number", "General", "Performance", "Number of upcoming cards to pre-generate in the background", 3),
        ),
        templates = listOf(
            ModelTemplates(
                id = 1001L,
                name = "Basic",
                isCloze = false,
                installed = true,
                bridge = true,
                templates = listOf(
                    TemplateState(0, "Card 1", "front", installed = true, bridge = true),
                    TemplateState(0, "Card 1", "back", installed = true, bridge = true),
                ),
            ),
            ModelTemplates(
                id = 1002L,
                name = "Cloze",
                isCloze = true,
                installed = true,
                bridge = true,
                templates = listOf(
                    TemplateState(0, "Cloze", "front", installed = true, bridge = true),
                    TemplateState(0, "Cloze", "back", installed = true, bridge = true),
                ),
            ),
        ),
        batch = BatchState(
            running = false,
            paused = false,
            done = 42,
            total = 50,
            ok = 40,
            failed = 1,
            skipped = 1,
        ),
        logs = listOf(
            LogRow(1L, "10:12:04 INFO  Bridge listening on 127.0.0.1:8766"),
            LogRow(2L, "10:12:05 INFO  AnkiDroid ContentProvider connected (2 note types)"),
            LogRow(3L, "10:12:18 INFO  POST /state nid=1712345678 ord=0 side=question"),
            LogRow(4L, "10:12:19 INFO  Generated hints & 4 options via gemini-2.5-flash (1.1s)"),
            LogRow(5L, "10:12:24 INFO  Pre-generated 2 upcoming cards in background"),
        ),
    )

    @Test
    fun captureAllScreensAndSupportDialog() {
        composeRule.setContent {
            AiHintsTheme {
                AppRootContent(
                    state = sampleState(),
                    autoPollLogs = false,
                )
            }
        }

        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("../screenshots/companion-status.png")

        composeRule.onNodeWithTag("nav_tab_cards").performClick()
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("../screenshots/companion-cards.png")

        composeRule.onNodeWithTag("nav_tab_batch").performClick()
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("../screenshots/companion-batch.png")

        composeRule.onNodeWithTag("nav_tab_settings").performClick()
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("../screenshots/companion-settings.png")

        composeRule.onNodeWithTag("nav_tab_logs").performClick()
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("../screenshots/companion-logs.png")

        composeRule.onNodeWithTag("nav_tab_status").performClick()
        composeRule.waitForIdle()

        composeRule.onNodeWithText("Support").performClick()
        composeRule.waitUntil(timeoutMillis = 10_000) {
            composeRule.onAllNodesWithText("Support AI-Hints").fetchSemanticsNodes().isNotEmpty()
        }
        composeRule.waitForIdle()
        composeRule.onRoot(useUnmergedTree = true).captureRoboImage("../screenshots/companion-support-top.png")
        composeRule.onNodeWithText("Ethereum", useUnmergedTree = true).performScrollTo()
        composeRule.waitForIdle()
        composeRule.onRoot(useUnmergedTree = true).captureRoboImage("../screenshots/companion-support-bottom.png")
    }
}
