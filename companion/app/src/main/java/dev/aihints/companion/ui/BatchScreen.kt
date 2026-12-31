package dev.aihints.companion.ui

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Cancel
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Search
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.TextButton
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

private val BATCH_QUERY_PRESETS = listOf("is:new", "is:due", "deck:*")

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun BatchScreen(
    state: UiState,
    modifier: Modifier,
    onStart: (String, Int, String, String, Boolean) -> Unit,
    onPause: () -> Unit,
    onResume: () -> Unit,
    onCancel: () -> Unit,
) {
    val provider = state.config["ai_provider"]?.toString().orEmpty()
    val model = (state.config["models"] as? Map<*, *>)?.get(provider)?.toString().orEmpty()

    var query by rememberSaveable { mutableStateOf("is:new") }
    var limit by rememberSaveable { mutableStateOf("20") }
    var providerField by rememberSaveable { mutableStateOf("") }
    var modelField by rememberSaveable { mutableStateOf("") }
    var skipExisting by rememberSaveable { mutableStateOf(true) }

    val batch = state.batch

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        if (batch != null) {
            val total = batch.total.coerceAtLeast(1)
            val targetProgress = (batch.done.toFloat() / total).coerceIn(0f, 1f)
            val animatedProgress by animateFloatAsState(
                targetValue = targetProgress,
                animationSpec = spring(
                    dampingRatio = Spring.DampingRatioNoBouncy,
                    stiffness = Spring.StiffnessLow,
                ),
                label = "batch_progress",
            )
            val pct = (targetProgress * 100).toInt()
            val statusLabel = when {
                batch.running && batch.paused -> "Paused"
                batch.running -> "Running"
                !batch.error.isNullOrBlank() -> "Stopped"
                else -> "Done"
            }

            ExpressiveHeroCard(
                title = "${batch.done} / ${if (batch.total == 0) "?" else batch.total} cards",
                subtitle = if (batch.total > 0) "$pct% complete" else "Preparing batch queue…",
                icon = Icons.Rounded.Bolt,
                positive = batch.running && !batch.paused,
                badgeText = statusLabel,
            ) {
                if (batch.running && batch.total == 0) {
                    LinearProgressIndicator(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(10.dp)
                            .clip(CircleShape),
                        strokeCap = StrokeCap.Round,
                    )
                } else {
                    LinearProgressIndicator(
                        progress = { animatedProgress },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(10.dp)
                            .clip(CircleShape),
                        strokeCap = StrokeCap.Round,
                    )
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    MetricTile(
                        value = batch.ok.toString(),
                        label = "OK",
                        modifier = Modifier.weight(1f),
                        containerColor = MaterialTheme.colorScheme.secondaryContainer,
                        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
                    )
                    MetricTile(
                        value = batch.failed.toString(),
                        label = "Failed",
                        modifier = Modifier.weight(1f),
                        containerColor = if (batch.failed > 0) {
                            MaterialTheme.colorScheme.errorContainer
                        } else {
                            MaterialTheme.colorScheme.surfaceContainerLowest.copy(alpha = 0.7f)
                        },
                        contentColor = if (batch.failed > 0) {
                            MaterialTheme.colorScheme.onErrorContainer
                        } else {
                            MaterialTheme.colorScheme.onSurface
                        },
                    )
                    MetricTile(
                        value = batch.skipped.toString(),
                        label = "Skipped",
                        modifier = Modifier.weight(1f),
                        containerColor = MaterialTheme.colorScheme.surfaceContainerLowest.copy(alpha = 0.7f),
                        contentColor = MaterialTheme.colorScheme.onSurface,
                    )
                }
                if (batch.running) {
                    ActionRow {
                        if (batch.paused) {
                            Button(onClick = onResume, shape = CircleShape) {
                                Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.size(6.dp))
                                Text("Resume")
                            }
                        } else {
                            FilledTonalButton(onClick = onPause, shape = CircleShape) {
                                Icon(Icons.Rounded.Pause, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.size(6.dp))
                                Text("Pause")
                            }
                        }
                        var confirmCancelBatch by rememberSaveable { mutableStateOf(false) }
                        OutlinedButton(
                            onClick = { confirmCancelBatch = true },
                            shape = CircleShape,
                            colors = ButtonDefaults.outlinedButtonColors(
                                contentColor = MaterialTheme.colorScheme.error,
                            ),
                        ) {
                            Icon(Icons.Rounded.Cancel, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Cancel")
                        }
                        if (confirmCancelBatch) {
                            AlertDialog(
                                onDismissRequest = { confirmCancelBatch = false },
                                shape = RoundedCornerShape(28.dp),
                                title = { Text("Cancel running batch?") },
                                text = { Text("Stops the current batch run. Hints already written to cards will be kept.") },
                                confirmButton = {
                                    Button(
                                        onClick = { confirmCancelBatch = false; onCancel() },
                                        shape = CircleShape,
                                        colors = ButtonDefaults.buttonColors(
                                            containerColor = MaterialTheme.colorScheme.error,
                                            contentColor = MaterialTheme.colorScheme.onError,
                                        ),
                                    ) { Text("Cancel batch") }
                                },
                                dismissButton = {
                                    TextButton(onClick = { confirmCancelBatch = false }, shape = CircleShape) { Text("Keep running") }
                                },
                            )
                        }
                    }
                }
                if (!batch.error.isNullOrBlank()) {
                    Text(
                        batch.error,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
        }

        SectionCard(
            title = "Batch generation",
            subtitle = "Runs the add-on's AI pipeline over an Anki search and writes hints to each note.",
            icon = Icons.Rounded.Bolt,
            iconContainerColor = MaterialTheme.colorScheme.primaryContainer,
            iconTint = MaterialTheme.colorScheme.onPrimaryContainer,
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                label = { Text("Anki search") },
                leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                supportingText = { Text("e.g. is:new deck:Japanese -tag:ai-hints::skipped") },
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                BATCH_QUERY_PRESETS.forEach { preset ->
                    AssistChip(
                        onClick = { query = preset },
                        shape = CircleShape,
                        label = { Text(preset, style = MaterialTheme.typography.labelSmall) },
                    )
                }
            }
            val parsedLimit = if (limit.isEmpty()) 0 else limit.toIntOrNull()
            val limitInvalid = limit.isNotEmpty() && parsedLimit == null
            OutlinedTextField(
                value = limit,
                onValueChange = { limit = it.filter { ch -> ch.isDigit() } },
                label = { Text("Limit") },
                isError = limitInvalid,
                supportingText = {
                    Text(if (limitInvalid) "Enter a valid number (0 = no limit)" else "0 = no limit")
                },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = providerField,
                onValueChange = { providerField = it },
                label = { Text("Provider override") },
                supportingText = { Text("Blank uses the configured provider (${provider.ifBlank { "default" }})") },
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = modelField,
                onValueChange = { modelField = it },
                label = { Text("Model override") },
                supportingText = { Text("Blank uses the configured model (${model.ifBlank { "default" }})") },
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        "Skip notes that already have hints",
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        "Only notes with no AI-Hints block are sent.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                ExpressiveSwitch(checked = skipExisting, onCheckedChange = { skipExisting = it })
            }
            ActionRow {
                Button(
                    enabled = batch?.running != true && state.backend.available && !limitInvalid,
                    onClick = {
                        onStart(
                            query.trim(),
                            parsedLimit ?: 0,
                            providerField.trim(),
                            modelField.trim(),
                            skipExisting,
                        )
                    },
                    shape = CircleShape,
                ) {
                    Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.size(6.dp))
                    Text("Start batch")
                }
            }
        }

        SectionCard(
            title = "Background execution",
            subtitle = null,
            icon = Icons.Rounded.Info,
            containerColor = MaterialTheme.colorScheme.surfaceContainer,
        ) {
            Text(
                "Batch generation runs in the background while the bridge keeps serving the reviewer. " +
                    "Progress is also emitted on the local event stream.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
