package dev.aihints.companion.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.CheckCircleOutline
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.automirrored.rounded.Label
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.TipsAndUpdates
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import dev.aihints.companion.anki.AnkiPort

private val SEARCH_PRESETS = listOf(
    "is:new",
    "is:due",
    "-tag:ai-hints",
    "-tag:ai-hints::skipped",
)

/**
 * Collection-wide actions that desktop exposes through the browser / deck
 * context menu: generate for a search, skip, unskip and clear.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CardsScreen(
    state: UiState,
    modifier: Modifier,
    onBulkAction: (String, String, Int) -> Unit,
    onBatch: (String, Int) -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    var limit by rememberSaveable { mutableStateOf("100") }
    var pending by rememberSaveable { mutableStateOf<String?>(null) }

    val canSearch = state.backend.capabilities.contains(AnkiPort.CAP_SEARCH)
    val batchRunning = state.batch?.running == true
    val limitValue = limit.toIntOrNull() ?: 0

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        SectionCard(
            title = "Find cards",
            subtitle = "Uses desktop Anki search syntax, e.g. deck:Japanese -tag:ai-hints::skipped.",
            icon = Icons.Rounded.Search,
            iconContainerColor = MaterialTheme.colorScheme.primaryContainer,
            iconTint = MaterialTheme.colorScheme.onPrimaryContainer,
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                label = { Text("Anki search (blank = all cards)") },
                leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                SEARCH_PRESETS.forEach { preset ->
                    AssistChip(
                        onClick = {
                            query = if (query.isBlank()) {
                                preset
                            } else if (!query.contains(preset)) {
                                "${query.trim()} $preset"
                            } else {
                                query
                            }
                        },
                        shape = CircleShape,
                        label = { Text(preset, style = MaterialTheme.typography.labelSmall) },
                    )
                }
            }
            OutlinedTextField(
                value = limit,
                onValueChange = { limit = it.filter { ch -> ch.isDigit() } },
                label = { Text("Limit") },
                supportingText = { Text("0 = no limit (the desktop “full scan” setting also applies)") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            if (!canSearch) {
                Text(
                    "This backend cannot search cards. Grant the AnkiDroid API permission to use these actions.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }
        }

        SectionCard(
            title = "Generate",
            subtitle = "Runs the same pipeline as desktop batch generation. Notes that already have hints are skipped.",
            icon = Icons.Rounded.AutoAwesome,
            containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f),
            iconContainerColor = MaterialTheme.colorScheme.primary,
            iconTint = MaterialTheme.colorScheme.onPrimary,
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Button(
                    enabled = canSearch && !batchRunning,
                    onClick = { onBatch(query.trim(), limitValue) },
                    shape = CircleShape,
                ) {
                    Icon(Icons.Rounded.AutoAwesome, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Generate for search")
                }
                if (batchRunning) {
                    StatusPill("Batch running", false)
                }
            }
            if (batchRunning) {
                Text(
                    "Progress is on the Batch tab. You can pause or cancel it there while reviewing.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        SectionCard(
            title = "Card actions",
            subtitle = "Desktop browser context menu equivalents for every card matching the search.",
            icon = Icons.Rounded.Tune,
        ) {
            ActionRow {
                FilledTonalButton(
                    enabled = canSearch,
                    onClick = { pending = "skip" },
                    shape = CircleShape,
                ) {
                    Icon(Icons.Rounded.Block, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Skip AI")
                }
                FilledTonalButton(
                    enabled = canSearch,
                    onClick = { pending = "unskip" },
                    shape = CircleShape,
                ) {
                    Icon(Icons.Rounded.CheckCircleOutline, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Unskip")
                }
                FilledTonalButton(
                    enabled = canSearch,
                    onClick = { pending = "tag_hinted" },
                    shape = CircleShape,
                ) {
                    Icon(Icons.AutoMirrored.Rounded.Label, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Tag hinted notes")
                }
                OutlinedButton(
                    enabled = canSearch,
                    onClick = { pending = "clear" },
                    shape = CircleShape,
                    colors = ButtonDefaults.outlinedButtonColors(
                        contentColor = MaterialTheme.colorScheme.error,
                    ),
                ) {
                    Icon(Icons.Rounded.DeleteSweep, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Clear hints")
                }
            }
            Text(
                "Skip writes the empty marker (and skip tag when enabled); Unskip removes it; " +
                    "Tag adds the configured hint tag to notes with hints; Clear deletes the stored hints block.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        SectionCard(
            title = "In-reviewer controls",
            subtitle = null,
            icon = Icons.Rounded.TipsAndUpdates,
            containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.45f),
            iconContainerColor = MaterialTheme.colorScheme.secondary,
            iconTint = MaterialTheme.colorScheme.onSecondary,
        ) {
            Text(
                "While the bridge is running, open a card in AnkiDroid. The floating ✨ button shows " +
                    "Generate/Regenerate, model picker, hints, options, refresh, skip/unskip, clear, " +
                    "undo/redo, and the app shortcut.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }

    val action = pending
    if (action != null) {
        val label = when (action) {
            "skip" -> "Skip AI generation"
            "unskip" -> "Allow AI generation again"
            "tag_hinted" -> "Tag notes with hints"
            else -> "Permanently clear hints"
        }
        AlertDialog(
            onDismissRequest = { pending = null },
            shape = RoundedCornerShape(28.dp),
            title = { Text(label, style = MaterialTheme.typography.headlineSmall) },
            text = {
                Text(
                    "Apply to every card matching \"${query.ifBlank { "all cards" }}\" " +
                        "(limit ${if (limitValue == 0) "none" else limitValue.toString()})?"
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        pending = null
                        onBulkAction(query.trim(), action, limitValue)
                    },
                    shape = CircleShape,
                    colors = if (action == "clear") {
                        ButtonDefaults.buttonColors(
                            containerColor = MaterialTheme.colorScheme.error,
                            contentColor = MaterialTheme.colorScheme.onError,
                        )
                    } else {
                        ButtonDefaults.buttonColors()
                    },
                ) { Text("Apply") }
            },
            dismissButton = {
                TextButton(onClick = { pending = null }, shape = CircleShape) { Text("Cancel") }
            },
        )
    }
}
