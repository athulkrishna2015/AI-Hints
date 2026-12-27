package dev.aihints.companion.ui.screenshot

import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import dev.aihints.companion.MainActivity
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w393dp-h873dp-420dpi")
class CompanionScreenshotsTest {
    @get:Rule
    val composeRule = createAndroidComposeRule<MainActivity>()

    @Test
    fun captureStatusAndSupportDialog() {
        composeRule.waitUntil(timeoutMillis = 60_000) {
            composeRule.onAllNodesWithText("Support").fetchSemanticsNodes().isNotEmpty()
        }
        composeRule.onRoot().captureRoboImage("screenshots/companion-status.png")

        composeRule.onNodeWithText("Support").performClick()
        composeRule.waitUntil(timeoutMillis = 20_000) {
            composeRule.onAllNodesWithText("Support AI-Hints").fetchSemanticsNodes().isNotEmpty()
        }
        composeRule.onRoot(useUnmergedTree = true).captureRoboImage("screenshots/companion-support-top.png")
        composeRule.onNodeWithText("Ethereum", useUnmergedTree = true).performScrollTo()
        composeRule.waitForIdle()
        composeRule.onRoot(useUnmergedTree = true).captureRoboImage("screenshots/companion-support-bottom.png")
    }
}
