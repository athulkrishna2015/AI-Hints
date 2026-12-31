package dev.aihints.companion.ui

import android.content.Intent
import androidx.core.content.FileProvider
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.FileDownload
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SmallFloatingActionButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

private enum class LogLevelFilter(val label: String) {
    ALL("All"),
    ERRORS("Errors"),
    WARNINGS("Warnings"),
}

private fun isErrorLine(text: String): Boolean =
    text.contains(" ERROR ", ignoreCase = true) ||
        text.contains(" E ", ignoreCase = false) ||
        text.contains("failed", ignoreCase = true)

private fun isWarningLine(text: String): Boolean =
    text.contains(" WARN", ignoreCase = true) ||
        text.contains(" W ", ignoreCase = false)

@Composable
fun LogsScreen(
    state: UiState,
    modifier: Modifier,
    onRefresh: () -> Unit,
    onClear: () -> Unit,
) {
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    var initialScrolled by remember { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    var levelFilterName by rememberSaveable { mutableStateOf(LogLevelFilter.ALL.name) }
    val levelFilter = remember(levelFilterName) {
        runCatching { LogLevelFilter.valueOf(levelFilterName) }.getOrDefault(LogLevelFilter.ALL)
    }
    var copied by remember { mutableStateOf(false) }
    var confirmClear by remember { mutableStateOf(false) }

    val visibleLogs = remember(state.logs, query, levelFilter) {
        state.logs.filter { row ->
            val levelMatches = when (levelFilter) {
                LogLevelFilter.ALL -> true
                LogLevelFilter.ERRORS -> isErrorLine(row.text)
                LogLevelFilter.WARNINGS -> isWarningLine(row.text)
            }
            levelMatches && (query.isBlank() || row.text.contains(query.trim(), ignoreCase = true))
        }
    }

    LaunchedEffect(visibleLogs.size, visibleLogs.lastOrNull()?.id, query, levelFilter) {
        copied = false
    }

    val exportLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/plain"),
    ) { uri ->
        if (uri != null) {
            val snapshot = visibleLogs.map { it.text }
            scope.launch(Dispatchers.IO) {
                runCatching {
                    context.contentResolver.openOutputStream(uri)?.use { out ->
                        out.write(snapshot.joinToString("\n").toByteArray(Charsets.UTF_8))
                    }
                }
            }
        }
    }

    val isNearBottom by remember {
        derivedStateOf {
            val info = listState.layoutInfo
            val lastVisible = info.visibleItemsInfo.lastOrNull()?.index ?: -1
            info.totalItemsCount > 0 && lastVisible >= info.totalItemsCount - 2
        }
    }

    LaunchedEffect(visibleLogs.lastOrNull()?.id, query, levelFilter) {
        if (visibleLogs.isNotEmpty() && !listState.isScrollInProgress) {
            if (!initialScrolled || isNearBottom) {
                listState.scrollToItem(visibleLogs.lastIndex)
                initialScrolled = true
            }
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            FilledTonalButton(onClick = onRefresh, shape = CircleShape) {
                Icon(Icons.Rounded.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Refresh")
            }
            OutlinedButton(
                enabled = state.logs.isNotEmpty(),
                onClick = { confirmClear = true },
                shape = CircleShape,
            ) {
                Icon(Icons.Rounded.DeleteOutline, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Clear")
            }
            Spacer(Modifier.weight(1f))
            InfoChip(
                if (visibleLogs.size == state.logs.size) {
                    "${state.logs.size} lines"
                } else {
                    "${visibleLogs.size} / ${state.logs.size} lines"
                },
            )
        }

        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            label = { Text("Search logs") },
            leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
            trailingIcon = if (query.isNotEmpty()) {
                {
                    IconButton(onClick = { query = "" }) {
                        Icon(Icons.Rounded.Close, contentDescription = "Clear search")
                    }
                }
            } else {
                null
            },
            singleLine = true,
            shape = ExpressiveFieldShape,
            modifier = Modifier.fillMaxWidth(),
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            LogLevelFilter.entries.forEach { filter ->
                FilterChip(
                    selected = levelFilter == filter,
                    onClick = { levelFilterName = filter.name },
                    label = { Text(filter.label) },
                )
            }
        }

        ActionRow {
            FilledTonalButton(
                enabled = visibleLogs.isNotEmpty(),
                onClick = {
                    clipboard.setText(AnnotatedString(visibleLogs.joinToString("\n") { it.text }))
                    copied = true
                },
                shape = CircleShape,
            ) {
                Icon(Icons.Rounded.ContentCopy, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text(if (copied) "Copied" else "Copy")
            }
            FilledTonalButton(
                enabled = visibleLogs.isNotEmpty(),
                onClick = { exportLauncher.launch("ai-hints-companion-logs.txt") },
                shape = CircleShape,
            ) {
                Icon(Icons.Rounded.FileDownload, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Export")
            }
            OutlinedButton(
                enabled = visibleLogs.isNotEmpty(),
                onClick = {
                    val snapshot = visibleLogs.map { it.text }
                    scope.launch {
                        val fileUri = withContext(Dispatchers.IO) {
                            runCatching {
                                val dir = File(context.cacheDir, "logs").apply { mkdirs() }
                                val file = File(dir, "ai-hints-companion-logs.txt")
                                file.writeText(snapshot.joinToString("\n"), Charsets.UTF_8)
                                FileProvider.getUriForFile(
                                    context,
                                    "${context.packageName}.fileprovider",
                                    file,
                                )
                            }.getOrNull()
                        }
                        val intent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_SUBJECT, "AI-Hints Companion logs")
                            if (fileUri != null) {
                                putExtra(Intent.EXTRA_STREAM, fileUri)
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            } else {
                                putExtra(Intent.EXTRA_TEXT, snapshot.joinToString("\n").take(100_000))
                            }
                        }
                        runCatching {
                            context.startActivity(Intent.createChooser(intent, "Share logs"))
                        }
                    }
                },
                shape = CircleShape,
            ) {
                Icon(Icons.Rounded.Share, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Share")
            }
        }

        Text(
            "App events and the add-on's rotating log file. API keys are never written to the log. " +
                "Copy, export and share use the currently filtered lines.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f),
        ) {
            Surface(
                modifier = Modifier.fillMaxSize(),
                shape = RoundedCornerShape(22.dp),
                color = MaterialTheme.colorScheme.surfaceContainerLowest,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)),
            ) {
                SelectionContainer {
                LazyColumn(
                    state = listState,
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(14.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    if (visibleLogs.isEmpty()) {
                        item(key = "empty") {
                            Text(
                                if (state.logs.isEmpty()) {
                                    "No log lines yet."
                                } else {
                                    "No lines match the current search/filter."
                                },
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                    items(visibleLogs, key = { it.id }) { row ->
                        val lineColor = when {
                            isErrorLine(row.text) -> MaterialTheme.colorScheme.error
                            isWarningLine(row.text) -> MaterialTheme.colorScheme.tertiary
                            else -> MaterialTheme.colorScheme.onSurface
                        }
                        Text(
                            text = row.text,
                            style = MaterialTheme.typography.bodySmall,
                            fontFamily = FontFamily.Monospace,
                            color = lineColor,
                        )
                    }
                }
                }
            }

            // Fully qualified: the unqualified name resolves to the
            // ColumnScope overload inside this Column/Box nesting.
            androidx.compose.animation.AnimatedVisibility(
                visible = visibleLogs.isNotEmpty() && !isNearBottom,
                enter = fadeIn() + scaleIn(),
                exit = fadeOut() + scaleOut(),
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(14.dp),
            ) {
                SmallFloatingActionButton(
                    onClick = {
                        scope.launch { listState.animateScrollToItem(visibleLogs.lastIndex) }
                    },
                    shape = CircleShape,
                    containerColor = MaterialTheme.colorScheme.primaryContainer,
                    contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                ) {
                    Icon(
                        Icons.Rounded.KeyboardArrowDown,
                        contentDescription = "Jump to bottom",
                    )
                }
            }
        }
    }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            shape = RoundedCornerShape(28.dp),
            title = { Text("Clear logs?") },
            text = { Text("This clears the in-app log buffer and the add-on's rotating log file on this device.") },
            confirmButton = {
                Button(
                    onClick = {
                        confirmClear = false
                        onClear()
                    },
                    shape = CircleShape,
                ) { Text("Clear") }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }, shape = CircleShape) { Text("Cancel") }
            },
        )
    }
}
