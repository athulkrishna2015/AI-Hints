package dev.aihints.companion.ui

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.json.JSONObject

val ExpressiveFieldShape = RoundedCornerShape(16.dp)

@Composable
fun SectionCard(
    title: String,
    subtitle: String? = null,
    icon: ImageVector? = null,
    containerColor: Color = MaterialTheme.colorScheme.surfaceContainerLow,
    iconContainerColor: Color = MaterialTheme.colorScheme.secondaryContainer,
    iconTint: Color = MaterialTheme.colorScheme.onSecondaryContainer,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.cardColors(containerColor = containerColor),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
    ) {
        Column(
            modifier = Modifier.padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                if (icon != null) {
                    Box(
                        modifier = Modifier
                            .size(40.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(iconContainerColor),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = icon,
                            contentDescription = null,
                            tint = iconTint,
                            modifier = Modifier.size(22.dp),
                        )
                    }
                }
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    if (!subtitle.isNullOrBlank()) {
                        Text(
                            text = subtitle,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
            content()
        }
    }
}

@Composable
fun ExpressiveHeroCard(
    title: String,
    subtitle: String,
    icon: ImageVector,
    positive: Boolean,
    badgeText: String,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    val containerColor = if (positive) {
        MaterialTheme.colorScheme.primaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceContainerHigh
    }
    val contentColor = if (positive) {
        MaterialTheme.colorScheme.onPrimaryContainer
    } else {
        MaterialTheme.colorScheme.onSurface
    }
    val iconBg = if (positive) {
        MaterialTheme.colorScheme.primary
    } else {
        MaterialTheme.colorScheme.outlineVariant
    }
    val iconFg = if (positive) {
        MaterialTheme.colorScheme.onPrimary
    } else {
        MaterialTheme.colorScheme.onSurfaceVariant
    }

    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(
            containerColor = containerColor,
            contentColor = contentColor,
        ),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
    ) {
        Column(
            modifier = Modifier.padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(iconBg),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = iconFg,
                        modifier = Modifier.size(26.dp),
                    )
                }
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        text = title,
                        style = MaterialTheme.typography.headlineSmall,
                        color = contentColor,
                    )
                    Text(
                        text = subtitle,
                        style = MaterialTheme.typography.bodySmall,
                        color = contentColor.copy(alpha = 0.8f),
                    )
                }
                StatusPill(badgeText, positive)
            }
            content()
        }
    }
}

@Composable
fun StatusPill(text: String, positive: Boolean, modifier: Modifier = Modifier) {
    val bg = if (positive) {
        MaterialTheme.colorScheme.secondaryContainer
    } else {
        MaterialTheme.colorScheme.tertiaryContainer
    }
    val fg = if (positive) {
        MaterialTheme.colorScheme.onSecondaryContainer
    } else {
        MaterialTheme.colorScheme.onTertiaryContainer
    }
    val dot = if (positive) {
        MaterialTheme.colorScheme.secondary
    } else {
        MaterialTheme.colorScheme.tertiary
    }
    Surface(
        modifier = modifier,
        shape = CircleShape,
        color = bg,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(7.dp)
                    .clip(CircleShape)
                    .background(dot),
            )
            Text(
                text = text,
                style = MaterialTheme.typography.labelMedium,
                color = fg,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
fun MetricTile(
    value: String,
    label: String,
    modifier: Modifier = Modifier,
    containerColor: Color = MaterialTheme.colorScheme.surfaceContainerHigh,
    contentColor: Color = MaterialTheme.colorScheme.onSurface,
) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(20.dp),
        color = containerColor,
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
        ) {
            Text(
                text = value,
                style = MaterialTheme.typography.titleLarge,
                color = contentColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = contentColor.copy(alpha = 0.72f),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
fun InfoChip(text: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = CircleShape,
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
        )
    }
}

@Composable
fun KeyValue(label: String, value: String, mono: Boolean = false) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            text = label,
            modifier = Modifier.width(108.dp),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = value.ifBlank { "—" },
            modifier = Modifier.weight(1f),
            style = MaterialTheme.typography.bodyMedium,
            fontFamily = if (mono) FontFamily.Monospace else FontFamily.Default,
            fontWeight = if (mono) FontWeight.Normal else FontWeight.Medium,
            color = MaterialTheme.colorScheme.onSurface,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ActionRow(content: @Composable () -> Unit) {
    FlowRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        content()
    }
}

@Composable
fun ExpandableHeader(title: String, subtitle: String?, expanded: Boolean, onToggle: () -> Unit) {
    val rotation by animateFloatAsState(
        targetValue = if (expanded) 180f else 0f,
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = Spring.StiffnessMedium,
        ),
        label = "expand_chevron",
    )
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .clickable(onClick = onToggle),
        shape = RoundedCornerShape(20.dp),
        color = if (expanded) {
            MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.55f)
        } else {
            MaterialTheme.colorScheme.surfaceContainerLow
        },
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                if (!subtitle.isNullOrBlank()) {
                    Text(
                        text = subtitle,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                    )
                }
            }
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.surfaceContainerHigh),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.ExpandMore,
                    contentDescription = if (expanded) "Collapse" else "Expand",
                    modifier = Modifier.rotate(rotation),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
fun ExpressiveSwitch(
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    Switch(
        checked = checked,
        onCheckedChange = onCheckedChange,
        modifier = modifier,
        thumbContent = if (checked) {
            {
                Icon(
                    imageVector = Icons.Rounded.Check,
                    contentDescription = null,
                    modifier = Modifier.size(SwitchDefaults.IconSize),
                )
            }
        } else null,
    )
}

/**
 * Generic editor for one add-on config key. The widget comes from the schema
 * generated out of `config.json` + the add-on docs.
 */
@Composable
fun ConfigField(
    schema: SchemaKey,
    value: Any?,
    onChange: (Any?) -> Unit,
) {
    when (schema.widget) {
        "switch" -> Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    schema.key,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.SemiBold,
                )
                if (schema.description.isNotBlank()) {
                    Text(
                        schema.description,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            ExpressiveSwitch(
                checked = value as? Boolean ?: false,
                onCheckedChange = onChange,
            )
        }

        "number" -> NumberField(schema, value, integer = true, onChange = onChange)
        "decimal" -> NumberField(schema, value, integer = false, onChange = onChange)

        "list" -> CommittedField(
            schema = schema,
            value = (value as? List<*>)?.joinToString(", ") { it.toString() } ?: "",
            onChange = { text ->
                onChange(text.split(',').map { it.trim() }.filter { it.isNotBlank() })
            },
        )

        "string_map" -> MapEditor(schema, value, secret = false, onChange = onChange)
        "secret_map" -> MapEditor(schema, value, secret = true, onChange = onChange)
        "list_map" -> ListMapEditor(schema, value, onChange = onChange)

        "json" -> JsonConfigField(
            schema = schema,
            value = (value as? Map<*, *>)?.let { JSONObject(it.toJsonStringMap()).toString(2) } ?: "{}",
            onChange = onChange,
        )

        "multiline" -> CommittedField(
            schema = schema,
            value = value?.toString() ?: "",
            multiline = true,
            onChange = onChange,
        )

        else -> CommittedField(
            schema = schema,
            value = value?.toString() ?: "",
            onChange = onChange,
        )
    }
}

@Composable
private fun JsonConfigField(schema: SchemaKey, value: String, onChange: (Any?) -> Unit) {
    var text by remember(schema.key) { mutableStateOf(value) }
    var errorText by remember(schema.key) { mutableStateOf<String?>(null) }
    LaunchedEffect(value) {
        if (value != text && errorText == null) text = value
    }
    OutlinedTextField(
        value = text,
        onValueChange = { newText ->
            text = newText
            try {
                val parsed = JSONObject(newText).toDeepMapPublic()
                errorText = null
                onChange(parsed)
            } catch (e: Exception) {
                errorText = e.message ?: "Invalid JSON"
            }
        },
        label = { Text(schema.key) },
        isError = errorText != null,
        supportingText = when {
            errorText != null -> { { Text(errorText!!, style = MaterialTheme.typography.bodySmall) } }
            schema.description.isNotBlank() -> { { Text(schema.description, style = MaterialTheme.typography.bodySmall) } }
            else -> null
        },
        singleLine = false,
        minLines = 3,
        maxLines = 8,
        shape = ExpressiveFieldShape,
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun NumberField(schema: SchemaKey, value: Any?, integer: Boolean, onChange: (Any?) -> Unit) {
    var text by remember(schema.key) { mutableStateOf(value?.toString() ?: "") }
    val invalid = if (integer) text.toIntOrNull() == null else text.toDoubleOrNull()?.isFinite() != true
    LaunchedEffect(value) {
        val external = value?.toString() ?: ""
        if (external != text) text = external
    }
    OutlinedTextField(
        value = text,
        onValueChange = { newText ->
            text = newText
            if (integer) newText.toIntOrNull()?.let(onChange)
            else newText.toDoubleOrNull()?.takeIf { it.isFinite() }?.let(onChange)
        },
        label = { Text(schema.key) },
        isError = invalid,
        supportingText = when {
            invalid -> { { Text(if (integer) "Enter a whole number" else "Enter a valid number", style = MaterialTheme.typography.bodySmall) } }
            schema.description.isNotBlank() -> { { Text(schema.description, style = MaterialTheme.typography.bodySmall) } }
            else -> null
        },
        keyboardOptions = KeyboardOptions(keyboardType = if (integer) KeyboardType.Number else KeyboardType.Decimal),
        singleLine = true,
        shape = ExpressiveFieldShape,
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun CommittedField(
    schema: SchemaKey,
    value: String,
    onChange: (String) -> Unit,
    multiline: Boolean = false,
) {
    var text by remember(schema.key) { mutableStateOf(value) }
    LaunchedEffect(value) {
        if (value != text) text = value
    }
    OutlinedTextField(
        value = text,
        onValueChange = {
            text = it
            onChange(it)
        },
        label = { Text(schema.key) },
        supportingText = if (schema.description.isNotBlank()) {
            { Text(schema.description, style = MaterialTheme.typography.bodySmall) }
        } else null,
        singleLine = !multiline,
        minLines = if (multiline) 4 else 1,
        shape = ExpressiveFieldShape,
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun MapEditor(schema: SchemaKey, value: Any?, secret: Boolean, onChange: (Any?) -> Unit) {
    val map = (value as? Map<*, *>) ?: emptyMap<Any?, Any?>()
    var showAll by remember(schema.key) { mutableStateOf(false) }
    val entries = map.entries.mapNotNull { entry ->
        entry.key?.toString()?.let { it to entry.value }
    }
    var touchedKeys by remember(schema.key) { mutableStateOf(setOf<String>()) }
    val filled = entries.filter { (k, v) -> v?.toString()?.isNotBlank() == true || k in touchedKeys }
    val visible = if (showAll) entries else filled.take(PREVIEW_LIMIT)

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    schema.key,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.SemiBold,
                )
                if (schema.description.isNotBlank()) {
                    Text(
                        schema.description,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            if (entries.size > PREVIEW_LIMIT) {
                TextButton(onClick = { showAll = !showAll }) {
                    Text(if (showAll) "Hide empty" else "Show all (${entries.size})")
                }
            }
        }
        if (!showAll && filled.isEmpty()) {
            Text(
                if (secret) "No keys set yet — tap Show all to add one."
                else "Nothing set yet — tap Show all to pick a value.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        visible.forEach { (key, rawValue) ->
            val external = rawValue?.toString() ?: ""
            var text by remember(schema.key, key) { mutableStateOf(external) }
            LaunchedEffect(external) {
                if (external != text) text = external
            }
            OutlinedTextField(
                value = text,
                onValueChange = { newText ->
                    text = newText
                    touchedKeys = touchedKeys + key
                    val copy = LinkedHashMap<String, Any?>()
                    map.forEach { (k, v) -> if (k != null) copy[k.toString()] = v }
                    copy[key] = newText
                    onChange(copy)
                },
                label = { Text(key) },
                singleLine = true,
                shape = ExpressiveFieldShape,
                visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

private const val PREVIEW_LIMIT = 8

@Composable
private fun ListMapEditor(schema: SchemaKey, value: Any?, onChange: (Any?) -> Unit) {
    val map = (value as? Map<*, *>) ?: emptyMap<Any?, Any?>()
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            schema.key,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.SemiBold,
        )
        map.forEach { (rawKey, rawValue) ->
            val key = rawKey?.toString() ?: return@forEach
            val joined = (rawValue as? List<*>)?.joinToString(", ") { it.toString() } ?: ""
            var text by remember(schema.key, key) { mutableStateOf(joined) }
            LaunchedEffect(joined) {
                if (joined != text) text = joined
            }
            OutlinedTextField(
                value = text,
                onValueChange = { newText ->
                    text = newText
                    val copy = LinkedHashMap<String, Any?>()
                    map.forEach { (k, v) -> if (k != null) copy[k.toString()] = v }
                    copy[key] = newText.split(',').map { it.trim() }.filter { it.isNotBlank() }
                    onChange(copy)
                },
                label = { Text(key) },
                singleLine = true,
                shape = ExpressiveFieldShape,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

private fun Map<*, *>.toJsonStringMap(): Map<String, Any?> {
    val out = LinkedHashMap<String, Any?>()
    forEach { (k, v) -> if (k != null) out[k.toString()] = v }
    return out
}

private fun JSONObject.toDeepMapPublic(): MutableMap<String, Any?> {
    val out = LinkedHashMap<String, Any?>()
    keys().forEach { key ->
        out[key] = when (val v = opt(key)) {
            is JSONObject -> v.toDeepMapPublic()
            is org.json.JSONArray -> (0 until v.length()).map { i ->
                when (val item = v.opt(i)) {
                    is JSONObject -> item.toDeepMapPublic()
                    else -> item
                }
            }
            JSONObject.NULL -> null
            else -> v
        }
    }
    return out
}
