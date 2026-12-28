package dev.aihints.companion.ui

import android.content.Intent
import android.graphics.BitmapFactory
import android.net.Uri
import android.webkit.WebView
import android.webkit.WebViewClient

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.Image
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppRoot(
    vm: AppViewModel,
    initialTab: Int = 0,
    tabRequest: Int = 0,
    onRequestAnkiPermission: () -> Unit,
    onOpenAnkiDroid: () -> Unit,
    onPickConfig: () -> Unit,
) {
    val state by vm.state.collectAsStateWithLifecycle()
    var tab by rememberSaveable { mutableIntStateOf(initialTab) }
    var showSupport by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val snackbar = remember { SnackbarHostState() }

    LaunchedEffect(tabRequest) {
        if (tabRequest > 0) tab = initialTab
    }

    LaunchedEffect(state.message, state.error) {
        val text = state.error ?: state.message ?: return@LaunchedEffect
        snackbar.currentSnackbarData?.dismiss()
        snackbar.showSnackbar(text)
        vm.consumeMessage()
    }

    LaunchedEffect(tab) {
        if (tab == 4) {
            vm.refreshLogs()
            while (true) {
                kotlinx.coroutines.delay(2000)
                vm.refreshLogs()
            }
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("AI-Hints", fontWeight = FontWeight.SemiBold)
                        Text(
                            if (state.bridgeRunning) {
                                "Bridge on port ${state.bridgePort}"
                            } else {
                                "Bridge stopped"
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    TextButton(onClick = { showSupport = true }) {
                        Icon(Icons.Default.Favorite, contentDescription = null)
                        Spacer(Modifier.size(4.dp))
                        Text("Support")
                    }
                    if (state.loading) {
                        androidx.compose.material3.CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                        )
                        Spacer(Modifier.size(12.dp))
                    } else {
                        TextButton(onClick = { vm.refresh() }) { Text("Refresh") }
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(snackbar) },
        bottomBar = {
            NavigationBar {
                NavigationBarItem(
                    selected = tab == 0,
                    onClick = { tab = 0 },
                    icon = { Icon(Icons.Default.CheckCircle, contentDescription = null) },
                    label = { Text("Status") },
                )
                NavigationBarItem(
                    selected = tab == 1,
                    onClick = { tab = 1 },
                    icon = { Icon(Icons.Default.Search, contentDescription = null) },
                    label = { Text("Cards") },
                )
                NavigationBarItem(
                    selected = tab == 2,
                    onClick = { tab = 2 },
                    icon = { Icon(Icons.Default.Bolt, contentDescription = null) },
                    label = { Text("Batch") },
                )
                NavigationBarItem(
                    selected = tab == 3,
                    onClick = { tab = 3 },
                    icon = { Icon(Icons.Default.Tune, contentDescription = null) },
                    label = { Text("Settings") },
                )
                NavigationBarItem(
                    selected = tab == 4,
                    onClick = { tab = 4 },
                    icon = { Icon(Icons.Default.Terminal, contentDescription = null) },
                    label = { Text("Logs") },
                )
            }
        },
    ) { padding ->
        when (tab) {
            0 -> StatusScreen(
                state = state,
                modifier = Modifier.padding(padding),
                onRefresh = { vm.refresh() },
                onStartBridge = { vm.startBridge() },
                onStopBridge = { vm.stopBridge() },
                onRestartBridge = { vm.restartBridge() },
                onRequestAnkiPermission = onRequestAnkiPermission,
                onOpenAnkiDroid = onOpenAnkiDroid,
                onInstallTemplates = { vm.installTemplates(null) },
                onRemoveTemplates = { vm.removeTemplates(null) },
                onInstallModel = { vm.installTemplates(it) },
                onRemoveModel = { vm.removeTemplates(it) },
                onStopAll = { vm.stopAll() },
                onPickConfig = onPickConfig,
                onSettings = { tab = 3 },
            )
            1 -> CardsScreen(
                state = state,
                modifier = Modifier.padding(padding),
                onBulkAction = { query, action, limit -> vm.bulkAction(query, action, limit) },
                onBatch = { query, limit -> vm.startBatch(query, limit, "", "", true) },
            )
            2 -> BatchScreen(
                state = state,
                modifier = Modifier.padding(padding),
                onStart = { query, limit, provider, model, skip -> vm.startBatch(query, limit, provider, model, skip) },
                onPause = { vm.pauseBatch() },
                onResume = { vm.resumeBatch() },
                onCancel = { vm.cancelBatch() },
            )
            3 -> SettingsScreen(
                state = state,
                modifier = Modifier.padding(padding),
                onValueChange = { key, value -> vm.setValue(key, value) },
                onApplyRawJson = { raw -> vm.replaceConfig(raw) },
                onSave = { vm.saveConfig() },
                onReset = { vm.resetConfig() },
                onImport = onPickConfig,
                onTestProvider = { provider, model -> vm.testProvider(provider, model) },
                onFetchModels = { provider -> vm.fetchModels(provider) },
                onSelectModel = { provider, model -> vm.selectModel(provider, model) },
                onCloseModels = { vm.closeFetchedModels() },
            )
            else -> LogsScreen(
                state = state,
                modifier = Modifier.padding(padding),
                onRefresh = { vm.refreshLogs() },
                onClear = { vm.clearLogs() },
            )
        }
    }

    if (showSupport) {
        AlertDialog(
            onDismissRequest = { showSupport = false },
            title = { Text("Support AI-Hints") },
            text = {
                Column(
                    modifier = Modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    AndroidView(
                        modifier = Modifier.fillMaxWidth().height(72.dp),
                        factory = { viewContext ->
                            WebView(viewContext).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                isVerticalScrollBarEnabled = false
                                isHorizontalScrollBarEnabled = false
                                setBackgroundColor(android.graphics.Color.TRANSPARENT)
                                webViewClient = object : WebViewClient() {
                                    @Suppress("DEPRECATION")
                                    override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                                        val uri = Uri.parse(url)
                                        if (uri.scheme == "https" && uri.host == "ko-fi.com") {
                                            viewContext.startActivity(Intent(Intent.ACTION_VIEW, uri))
                                        }
                                        return true
                                    }
                                }
                                loadDataWithBaseURL(
                                    "https://ko-fi.com/",
                                    """
                                    <html><head><meta name="viewport" content="width=device-width, initial-scale=1">
                                    <style>body{background:transparent;margin:0;padding:0;overflow:hidden;text-align:center;line-height:42px}.kofi-button-col{display:inline-block;vertical-align:middle}</style>
                                    </head><body>
                                    <script src="https://storage.ko-fi.com/cdn/widget/Widget_2.js"></script>
                                    <script>kofiwidget2.init('Support me on Ko-fi','#72a4f2','D1D01W6NQT');kofiwidget2.draw();</script>
                                    </body></html>
                                    """.trimIndent(),
                                    "text/html",
                                    "UTF-8",
                                    null,
                                )
                            }
                        },
                        onRelease = { webView ->
                            webView.stopLoading()
                            webView.destroy()
                        },
                    )
                    Spacer(Modifier.height(12.dp))
                    Text("Support is optional and helps with ongoing development.")
                    Spacer(Modifier.height(8.dp))
                    listOf("UPI" to "UPI.jpg", "Bitcoin" to "BTC.jpg", "Ethereum" to "ETH.jpg").forEach { (label, file) ->
                        val image = remember(file) {
                            runCatching {
                                context.assets.open("Support/$file").use { BitmapFactory.decodeStream(it) }
                            }.getOrNull()
                        }
                        Text(label, style = MaterialTheme.typography.titleSmall)
                        if (image != null) {
                            Image(
                                bitmap = image.asImageBitmap(),
                                contentDescription = "$label support QR code",
                                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
                                contentScale = ContentScale.FillWidth,
                            )
                        }
                    }
                    Text("UPI address: athulkrishnasv2015-2@okhdfcbank", style = MaterialTheme.typography.bodySmall)
                    Text("BTC: bc1qrrek3m7sr33qujjrktj949wav6mehdsk057cfx", style = MaterialTheme.typography.bodySmall)
                    Text("ETH: 0xce6899e4903EcB08bE5Be65E44549fadC3F45D27", style = MaterialTheme.typography.bodySmall)
                }
            },
            confirmButton = { TextButton(onClick = { showSupport = false }) { Text("Close") } },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun StatusScreen(
    state: UiState,
    modifier: Modifier,
    onRefresh: () -> Unit,
    onStartBridge: () -> Unit,
    onStopBridge: () -> Unit,
    onRestartBridge: () -> Unit,
    onRequestAnkiPermission: () -> Unit,
    onOpenAnkiDroid: () -> Unit,
    onInstallTemplates: () -> Unit,
    onRemoveTemplates: () -> Unit,
    onInstallModel: (Long) -> Unit,
    onRemoveModel: (Long) -> Unit,
    onStopAll: () -> Unit,
    onPickConfig: () -> Unit,
    onSettings: () -> Unit,
) {
    val installed = state.templates.count { it.installed }
    val total = state.templates.size
    val provider = state.config["ai_provider"]?.toString().orEmpty()
    val model = (state.config["models"] as? Map<*, *>)?.get(provider)?.toString().orEmpty()
    val keys = (state.config["api_keys"] as? Map<*, *>)?.entries
        ?.filter { (_, value) -> value?.toString()?.isNotBlank() == true }
        ?.map { it.key.toString() }
        ?.sorted()
        .orEmpty()

    PullToRefreshBox(
        isRefreshing = state.loading,
        onRefresh = onRefresh,
        modifier = modifier.fillMaxSize(),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
            SectionCard("Reviewer bridge", "Serves the add-on renderer to AnkiDroid's card WebView.") {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    StatusPill(
                        if (state.bridgeRunning) "Running" else "Stopped",
                        state.bridgeRunning,
                    )
                    Spacer(Modifier.size(8.dp))
                    Text(
                        "127.0.0.1:${state.bridgePort}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                ActionRow {
                    if (state.bridgeRunning) {
                        OutlinedButton(onClick = onStopBridge) {
                            Icon(Icons.Default.Stop, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Stop")
                        }
                        OutlinedButton(onClick = onRestartBridge) {
                            Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Restart")
                        }
                    } else {
                        Button(onClick = onStartBridge) {
                            Icon(Icons.Default.PlayArrow, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Start bridge")
                        }
                    }
                }
            }
        }

        item {
            SectionCard("AnkiDroid connection", "The AnkiDroid API exposes notes, tags and card templates.") {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    StatusPill(
                        if (state.backend.available) state.backend.label else "Not connected",
                        state.backend.available,
                    )
                }
                if (!state.backend.available) {
                    Text(
                        state.backend.reason,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                ActionRow {
                    if (!state.backend.available) {
                        Button(onClick = onRequestAnkiPermission) { Text("Grant API access") }
                    }
                    OutlinedButton(onClick = onOpenAnkiDroid) { Text("Open AnkiDroid") }
                }
                if (state.backend.available) {
                    KeyValue(
                        "Capabilities",
                        state.backend.capabilities.sorted().joinToString(", ").ifBlank { "notes only" },
                    )
                }
            }
        }

        item {
            SectionCard(
                "Add-on core",
                "Bundled renderer and AI engine, synced from the desktop add-on.",
            ) {
                KeyValue("Version", state.addonVersion.ifBlank { "—" }, mono = true)
                KeyValue("Provider", provider.ifBlank { "—" })
                KeyValue("Model", model.ifBlank { "—" })
                KeyValue(
                    "API keys",
                    if (keys.isEmpty()) "none" else keys.joinToString(", "),
                )
                ActionRow {
                    OutlinedButton(onClick = onPickConfig) { Text("Import meta.json") }
                    OutlinedButton(onClick = onSettings) { Text("Open settings") }
                }
                ActionRow {
                    OutlinedButton(onClick = onStopAll) { Text("Stop all AI work") }
                }
            }
        }

        item {
            SectionCard(
                "Card templates",
                "$installed of $total note types have the AI-Hints block.",
            ) {
                ActionRow {
                    Button(onClick = onInstallTemplates) { Text("Install / repair") }
                    OutlinedButton(onClick = onRemoveTemplates) { Text("Remove") }
                }
                Text(
                    "Installing templates changes the note type, which triggers a full AnkiWeb sync — the same as on desktop.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        if (state.templates.isNotEmpty()) {
            item {
                var expanded by rememberSaveable { mutableStateOf(false) }
                ExpandableHeader(
                    title = "Note types",
                    subtitle = "$total installed/missing templates",
                    expanded = expanded,
                    onToggle = { expanded = !expanded },
                )
                if (expanded) {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        state.templates.forEach { model ->
                            TemplateRow(
                                model = model,
                                onInstallModel = { onInstallModel(model.id) },
                                onRemoveModel = { onRemoveModel(model.id) },
                            )
                        }
                    }
                }
            }
        }

        item { Spacer(Modifier.height(8.dp)) }
    }
    }
}

@Composable
private fun TemplateRow(
    model: ModelTemplates,
    onInstallModel: () -> Unit,
    onRemoveModel: () -> Unit,
) {
    SectionCard(model.name, if (model.isCloze) "Cloze" else "Standard") {
        Row(verticalAlignment = Alignment.CenterVertically) {
            StatusPill(if (model.installed) "Installed" else "Missing", model.installed)
            if (model.bridge) {
                Spacer(Modifier.size(6.dp))
                StatusPill("Bridge JS", true)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = onInstallModel) { Text("Install / repair") }
            OutlinedButton(onClick = onRemoveModel) { Text("Remove") }
        }
        model.templates.forEach { template ->
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "${template.ord + 1}. ${template.name}",
                    modifier = Modifier.weight(1f),
                    style = MaterialTheme.typography.bodySmall,
                )
                Text(
                    template.side,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.size(8.dp))
                StatusPill(if (template.installed) "ok" else "—", template.installed)
            }
        }
    }
}
