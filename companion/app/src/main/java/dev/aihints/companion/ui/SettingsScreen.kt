package dev.aihints.companion.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.CloudDownload
import androidx.compose.material.icons.rounded.Code
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.RestartAlt
import androidx.compose.material.icons.rounded.Save
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.UploadFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.aihints.companion.core.prettyJson
import org.json.JSONObject

private val ESSENTIALS = listOf(
    "ai_provider",
    "api_keys",
    "models",
    "generate_hints_enabled",
    "generate_options_enabled",
    "auto_show_hints",
    "auto_show_options",
    "auto_show_hints_answer",
    "auto_show_options_answer",
    "show_on_card",
    "manual_show_hints",
    "manual_show_options",
    "options_before_hints",
    "options_count",
    "rate_good_on_correct",
    "rate_again_on_wrong",
    "tag_hinted_notes",
    "tag_skipped_notes",
    "hint_tag",
    "skip_tag",
    "provider_priority",
    "global_model_priority",
    "system_prompt",
    "additional_system_instructions",
    "debug_logging",
)

private val SETTINGS_SECTIONS = listOf("Essentials", "All keys", "Raw JSON")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    state: UiState,
    modifier: Modifier,
    onValueChange: (String, Any?) -> Unit,
    onApplyRawJson: (String) -> Unit,
    onSave: () -> Unit,
    onReset: () -> Unit,
    onImport: () -> Unit,
    onTestProvider: (String, String) -> Unit,
    onFetchModels: (String) -> Unit,
    onSelectModel: (String, String) -> Unit,
    onCloseModels: () -> Unit,
) {
    var section by rememberSaveable { mutableIntStateOf(0) }
    var expandedGroups by remember { mutableStateOf(setOf<String>()) }
    var rawText by rememberSaveable { mutableStateOf(prettyJson(state.config)) }
    var rawDirty by rememberSaveable { mutableStateOf(false) }
    var rawError by remember { mutableStateOf<String?>(null) }
    var confirmReset by remember { mutableStateOf(false) }

    LaunchedEffect(state.config) {
        if (!rawDirty) {
            rawText = prettyJson(state.config)
            rawError = null
        }
    }

    val schemaByKey = remember(state.schema) { state.schema.associateBy { it.key } }
    val provider = state.config["ai_provider"]?.toString().orEmpty()
    val model = (state.config["models"] as? Map<*, *>)?.get(provider)?.toString().orEmpty()

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                SETTINGS_SECTIONS.forEachIndexed { index, label ->
                    SegmentedButton(
                        selected = section == index,
                        onClick = { section = index },
                        shape = SegmentedButtonDefaults.itemShape(
                            index = index,
                            count = SETTINGS_SECTIONS.size,
                        ),
                    ) {
                        Text(label, style = MaterialTheme.typography.labelLarge)
                    }
                }
            }
        }

        if (section == 0) {
            item {
                SectionCard(
                    title = "Provider",
                    subtitle = "Every add-on provider is available; keys stay on this device only.",
                    icon = Icons.Rounded.AutoAwesome,
                    iconContainerColor = MaterialTheme.colorScheme.primaryContainer,
                    iconTint = MaterialTheme.colorScheme.onPrimaryContainer,
                ) {
                    KeyValue("Provider", provider.ifBlank { "—" })
                    KeyValue("Model", model.ifBlank { "—" }, mono = true)
                    ActionRow {
                        FilledTonalButton(onClick = onImport, shape = CircleShape) {
                            Icon(Icons.Rounded.UploadFile, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Import meta.json")
                        }
                        FilledTonalButton(
                            enabled = provider.isNotBlank(),
                            onClick = { onTestProvider(provider, model) },
                            shape = CircleShape,
                        ) {
                            Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Test provider")
                        }
                        OutlinedButton(
                            enabled = provider.isNotBlank() && !state.fetchingModels,
                            onClick = { onFetchModels(provider) },
                            shape = CircleShape,
                        ) {
                            Icon(Icons.Rounded.CloudDownload, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text(if (state.fetchingModels) "Fetching…" else "Fetch models")
                        }
                    }
                }
            }
            item {
                val enabled = state.config["use_global_model_priority"] as? Boolean ?: false
                val allRows = (state.config["global_model_priority"] as? List<*>).orEmpty()
                val disabledSet = (state.config["disabled_global_model_priority"] as? List<*>).orEmpty()
                    .mapNotNull { entry ->
                        when (entry) {
                            is List<*> -> if (entry.size >= 2) "${entry[0]}:${entry[1]}" else null
                            is String -> entry.takeIf { it.contains(":") }
                            else -> null
                        }
                    }
                    .toSet()
                val activeRows = allRows.count { entry ->
                    val key = when (entry) {
                        is List<*> -> if (entry.size >= 2) "${entry[0]}:${entry[1]}" else null
                        is String -> entry.takeIf { it.contains(":") }
                        else -> null
                    }
                    key != null && key !in disabledSet
                }
                SectionCard(
                    title = "Advanced fallback matrix",
                    subtitle = "Imported from desktop meta.json and used by Generate requests.",
                    icon = Icons.Rounded.SwapHoriz,
                ) {
                    StatusPill(if (enabled) "Matrix enabled" else "Matrix disabled", enabled)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        MetricTile(
                            value = activeRows.toString(),
                            label = "Active",
                            modifier = Modifier.weight(1f),
                            containerColor = MaterialTheme.colorScheme.secondaryContainer,
                            contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
                        )
                        MetricTile(
                            value = allRows.size.toString(),
                            label = "Total rows",
                            modifier = Modifier.weight(1f),
                        )
                        MetricTile(
                            value = disabledSet.size.toString(),
                            label = "Disabled",
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
            }
            items(ESSENTIALS.filter { it in state.config }, key = { "essential-$it" }) { key ->
                val schema = schemaByKey[key] ?: SchemaKey(key, "text", "Essentials", "Essentials", "", null)
                SectionCard(schema.key, null) {
                    ConfigField(
                        schema = schema,
                        value = state.config[key],
                        onChange = { value -> onValueChange(key, value) },
                    )
                }
            }
        }

        if (section == 1) {
            val grouped = state.schema.groupBy { it.group.ifBlank { "Other" } }
            grouped.forEach { (group, keys) ->
                item(key = "group-$group") {
                    val expanded = group in expandedGroups
                    ExpandableHeader(
                        title = group,
                        subtitle = "${keys.size} settings",
                        expanded = expanded,
                        onToggle = {
                            expandedGroups = if (expanded) expandedGroups - group else expandedGroups + group
                        },
                    )
                }
                if (group in expandedGroups) {
                    items(keys, key = { "key-${it.key}" }) { schema ->
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(20.dp),
                            color = MaterialTheme.colorScheme.surfaceContainerLow,
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(14.dp),
                            ) {
                                ConfigField(
                                    schema = schema,
                                    value = state.config[schema.key],
                                    onChange = { value -> onValueChange(schema.key, value) },
                                )
                            }
                        }
                    }
                }
            }
        }

        if (section == 2) {
            item {
                SectionCard(
                    title = "Raw configuration",
                    subtitle = "The full add-on config, exactly as the AI core reads it.",
                    icon = Icons.Rounded.Code,
                ) {
                    OutlinedTextField(
                        value = rawText,
                        onValueChange = { text ->
                            rawText = text
                            rawDirty = true
                            rawError = try {
                                JSONObject(text)
                                null
                            } catch (e: Exception) {
                                e.message ?: "invalid JSON"
                            }
                        },
                        label = { Text("config.json") },
                        isError = rawError != null,
                        supportingText = if (rawError != null) {
                            { Text(rawError!!, style = MaterialTheme.typography.bodySmall) }
                        } else null,
                        textStyle = TextStyle(
                            fontFamily = FontFamily.Monospace,
                            fontSize = 12.sp,
                            lineHeight = 17.sp,
                        ),
                        shape = ExpressiveFieldShape,
                        minLines = 12,
                        maxLines = 24,
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 240.dp, max = 420.dp),
                    )
                    ActionRow {
                        Button(
                            enabled = rawError == null,
                            onClick = {
                                rawDirty = false
                                onApplyRawJson(rawText)
                            },
                            shape = CircleShape,
                        ) { Text("Apply raw JSON") }
                        OutlinedButton(
                            onClick = {
                                rawText = prettyJson(state.config)
                                rawDirty = false
                                rawError = null
                            },
                            shape = CircleShape,
                        ) {
                            Text("Revert")
                        }
                    }
                }
            }
        }

        item {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(24.dp),
                color = MaterialTheme.colorScheme.surfaceContainerHigh,
            ) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    ActionRow {
                        Button(onClick = onSave, shape = CircleShape) {
                            Icon(Icons.Rounded.Save, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Save settings")
                        }
                        OutlinedButton(onClick = { confirmReset = true }, shape = CircleShape) {
                            Icon(Icons.Rounded.RestartAlt, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Reset defaults")
                        }
                    }
                    Text(
                        "Settings are stored in the app's private directory and are never bundled into the APK.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = FontWeight.Normal,
                    )
                }
            }
        }
    }

    if (state.fetchedProvider.isNotBlank()) {
        AlertDialog(
            onDismissRequest = onCloseModels,
            shape = RoundedCornerShape(28.dp),
            title = {
                Text(
                    "Models · ${state.fetchedProvider}",
                    style = MaterialTheme.typography.headlineSmall,
                )
            },
            text = {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .heightIn(max = 360.dp)
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    if (state.fetchedModels.isEmpty()) {
                        Text(
                            when {
                                state.fetchingModels -> "Fetching…"
                                !state.error.isNullOrBlank() -> state.error
                                else -> "No models were returned."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = if (!state.fetchingModels && !state.error.isNullOrBlank()) {
                                MaterialTheme.colorScheme.error
                            } else {
                                MaterialTheme.colorScheme.onSurfaceVariant
                            },
                        )
                    }
                    state.fetchedModels.forEachIndexed { idx, name ->
                        TextButton(
                            onClick = { onSelectModel(state.fetchedProvider, name) },
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(14.dp),
                        ) {
                            Text(
                                name,
                                modifier = Modifier.fillMaxWidth(),
                                fontFamily = FontFamily.Monospace,
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        if (idx < state.fetchedModels.lastIndex) {
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f))
                        }
                    }
                }
            },
            confirmButton = {
                FilledTonalButton(onClick = onCloseModels, shape = CircleShape) { Text("Close") }
            },
            dismissButton = {
                TextButton(
                    enabled = !state.fetchingModels,
                    onClick = { onFetchModels(state.fetchedProvider) },
                    shape = CircleShape,
                ) { Text("Refresh") }
            },
        )
    }

    if (confirmReset) {
        AlertDialog(
            onDismissRequest = { confirmReset = false },
            shape = RoundedCornerShape(28.dp),
            title = { Text("Reset settings to defaults?") },
            text = { Text("This resets all add-on settings and clears saved API keys on this device.") },
            confirmButton = {
                Button(
                    onClick = {
                        confirmReset = false
                        rawDirty = false
                        onReset()
                    },
                    shape = CircleShape,
                ) { Text("Reset") }
            },
            dismissButton = {
                TextButton(onClick = { confirmReset = false }, shape = CircleShape) { Text("Cancel") }
            },
        )
    }
}
