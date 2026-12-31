package dev.aihints.companion.ui

import android.content.Intent
import android.graphics.BitmapFactory
import android.net.Uri
import android.graphics.Bitmap
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.layout.imePadding
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Terminal
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Dangerous
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Favorite
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.Layers
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.UploadFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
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
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.compose.collectAsStateWithLifecycle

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
    AppRootContent(
        state = state,
        initialTab = initialTab,
        tabRequest = tabRequest,
        onConsumeMessage = { vm.consumeMessage() },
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
        onBulkAction = { query, action, limit -> vm.bulkAction(query, action, limit) },
        onStartBatch = { query, limit, provider, model, skip -> vm.startBatch(query, limit, provider, model, skip) },
        onPauseBatch = { vm.pauseBatch() },
        onResumeBatch = { vm.resumeBatch() },
        onCancelBatch = { vm.cancelBatch() },
        onValueChange = { key, value -> vm.setValue(key, value) },
        onApplyRawJson = { raw -> vm.replaceConfig(raw) },
        onSaveConfig = { vm.saveConfig() },
        onResetConfig = { vm.resetConfig() },
        onTestProvider = { provider, model -> vm.testProvider(provider, model) },
        onFetchModels = { provider -> vm.fetchModels(provider) },
        onSelectModel = { provider, model -> vm.selectModel(provider, model) },
        onCloseModels = { vm.closeFetchedModels() },
        onRefreshLogs = { vm.refreshLogs() },
        onClearLogs = { vm.clearLogs() },
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun AppRootContent(
    state: UiState,
    initialTab: Int = 0,
    tabRequest: Int = 0,
    autoPollLogs: Boolean = true,
    onConsumeMessage: () -> Unit = {},
    onRefresh: () -> Unit = {},
    onStartBridge: () -> Unit = {},
    onStopBridge: () -> Unit = {},
    onRestartBridge: () -> Unit = {},
    onRequestAnkiPermission: () -> Unit = {},
    onOpenAnkiDroid: () -> Unit = {},
    onInstallTemplates: () -> Unit = {},
    onRemoveTemplates: () -> Unit = {},
    onInstallModel: (Long) -> Unit = {},
    onRemoveModel: (Long) -> Unit = {},
    onStopAll: () -> Unit = {},
    onPickConfig: () -> Unit = {},
    onBulkAction: (String, String, Int) -> Unit = { _, _, _ -> },
    onStartBatch: (String, Int, String, String, Boolean) -> Unit = { _, _, _, _, _ -> },
    onPauseBatch: () -> Unit = {},
    onResumeBatch: () -> Unit = {},
    onCancelBatch: () -> Unit = {},
    onValueChange: (String, Any?) -> Unit = { _, _ -> },
    onApplyRawJson: (String) -> Unit = {},
    onSaveConfig: () -> Unit = {},
    onResetConfig: () -> Unit = {},
    onTestProvider: (String, String) -> Unit = { _, _ -> },
    onFetchModels: (String) -> Unit = {},
    onSelectModel: (String, String) -> Unit = { _, _ -> },
    onCloseModels: () -> Unit = {},
    onRefreshLogs: () -> Unit = {},
    onClearLogs: () -> Unit = {},
) {
    var tab by rememberSaveable { mutableIntStateOf(initialTab) }
    var showSupport by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val snackbar = remember { SnackbarHostState() }
    val scrollBehavior = TopAppBarDefaults.pinnedScrollBehavior()

    val lifecycleOwner = LocalLifecycleOwner.current

    LaunchedEffect(tabRequest, initialTab) {
        if (tabRequest > 0) tab = initialTab
    }

    LaunchedEffect(state.message, state.error) {
        val text = state.error ?: state.message ?: return@LaunchedEffect
        snackbar.currentSnackbarData?.dismiss()
        snackbar.showSnackbar(text)
        onConsumeMessage()
    }

    LaunchedEffect(tab, autoPollLogs, lifecycleOwner) {
        if (tab == 4 && autoPollLogs) {
            lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
                onRefreshLogs()
                while (true) {
                    kotlinx.coroutines.delay(2000)
                    onRefreshLogs()
                }
            }
        }
    }

    Scaffold(
        modifier = Modifier
            .nestedScroll(scrollBehavior.nestedScrollConnection)
            .imePadding(),
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                scrollBehavior = scrollBehavior,
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    scrolledContainerColor = MaterialTheme.colorScheme.surfaceContainer,
                ),
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text(
                            "AI-Hints",
                            style = MaterialTheme.typography.titleLarge,
                        )
                        StatusPill(
                            text = if (state.bridgeRunning) ":${state.bridgePort}" else "Stopped",
                            positive = state.bridgeRunning,
                        )
                    }
                },
                actions = {
                    FilledTonalButton(
                        onClick = { showSupport = true },
                        shape = CircleShape,
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Icon(
                            Icons.Rounded.Favorite,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                        Spacer(Modifier.size(6.dp))
                        Text("Support", style = MaterialTheme.typography.labelMedium)
                    }
                    Spacer(Modifier.size(6.dp))
                    if (state.loading) {
                        CircularProgressIndicator(
                            modifier = Modifier
                                .padding(horizontal = 10.dp)
                                .size(20.dp),
                            strokeWidth = 2.5.dp,
                        )
                    } else {
                        FilledTonalIconButton(onClick = onRefresh) {
                            Icon(
                                Icons.Rounded.Refresh,
                                contentDescription = "Refresh",
                            )
                        }
                    }
                    Spacer(Modifier.size(4.dp))
                },
            )
        },
        snackbarHost = {
            SnackbarHost(snackbar) { data ->
                Snackbar(
                    snackbarData = data,
                    shape = RoundedCornerShape(18.dp),
                    containerColor = MaterialTheme.colorScheme.inverseSurface,
                    contentColor = MaterialTheme.colorScheme.inverseOnSurface,
                )
            }
        },
        bottomBar = {
            NavigationBar(
                containerColor = MaterialTheme.colorScheme.surfaceContainer,
                tonalElevation = 0.dp,
            ) {
                NavigationBarItem(
                    modifier = Modifier.testTag("nav_tab_status"),
                    selected = tab == 0,
                    onClick = { tab = 0 },
                    icon = {
                        Icon(
                            if (tab == 0) Icons.Filled.CheckCircle else Icons.Outlined.CheckCircle,
                            contentDescription = null,
                        )
                    },
                    label = { Text("Status") },
                )
                NavigationBarItem(
                    modifier = Modifier.testTag("nav_tab_cards"),
                    selected = tab == 1,
                    onClick = { tab = 1 },
                    icon = {
                        Icon(
                            if (tab == 1) Icons.Filled.Search else Icons.Outlined.Search,
                            contentDescription = null,
                        )
                    },
                    label = { Text("Cards") },
                )
                NavigationBarItem(
                    modifier = Modifier.testTag("nav_tab_batch"),
                    selected = tab == 2,
                    onClick = { tab = 2 },
                    icon = {
                        BadgedBox(
                            badge = {
                                if (state.batch?.running == true) {
                                    Badge(containerColor = MaterialTheme.colorScheme.tertiary)
                                }
                            },
                        ) {
                            Icon(
                                if (tab == 2) Icons.Filled.Bolt else Icons.Outlined.Bolt,
                                contentDescription = null,
                            )
                        }
                    },
                    label = { Text("Batch") },
                )
                NavigationBarItem(
                    modifier = Modifier.testTag("nav_tab_settings"),
                    selected = tab == 3,
                    onClick = { tab = 3 },
                    icon = {
                        Icon(
                            if (tab == 3) Icons.Filled.Tune else Icons.Outlined.Tune,
                            contentDescription = null,
                        )
                    },
                    label = { Text("Settings") },
                )
                NavigationBarItem(
                    modifier = Modifier.testTag("nav_tab_logs"),
                    selected = tab == 4,
                    onClick = { tab = 4 },
                    icon = {
                        Icon(
                            if (tab == 4) Icons.Filled.Terminal else Icons.Outlined.Terminal,
                            contentDescription = null,
                        )
                    },
                    label = { Text("Logs") },
                )
            }
        },
    ) { padding ->
        AnimatedContent(
            targetState = tab,
            transitionSpec = {
                fadeIn(animationSpec = tween(180)) togetherWith fadeOut(animationSpec = tween(120))
            },
            label = "tab_content",
        ) { activeTab ->
            when (activeTab) {
                0 -> StatusScreen(
                    state = state,
                    modifier = Modifier.padding(padding),
                    onRefresh = onRefresh,
                    onStartBridge = onStartBridge,
                    onStopBridge = onStopBridge,
                    onRestartBridge = onRestartBridge,
                    onRequestAnkiPermission = onRequestAnkiPermission,
                    onOpenAnkiDroid = onOpenAnkiDroid,
                    onInstallTemplates = onInstallTemplates,
                    onRemoveTemplates = onRemoveTemplates,
                    onInstallModel = onInstallModel,
                    onRemoveModel = onRemoveModel,
                    onStopAll = onStopAll,
                    onPickConfig = onPickConfig,
                    onSettings = { tab = 3 },
                )
                1 -> CardsScreen(
                    state = state,
                    modifier = Modifier.padding(padding),
                    onBulkAction = onBulkAction,
                    onBatch = { query, limit -> onStartBatch(query, limit, "", "", true) },
                )
                2 -> BatchScreen(
                    state = state,
                    modifier = Modifier.padding(padding),
                    onStart = onStartBatch,
                    onPause = onPauseBatch,
                    onResume = onResumeBatch,
                    onCancel = onCancelBatch,
                )
                3 -> SettingsScreen(
                    state = state,
                    modifier = Modifier.padding(padding),
                    onValueChange = onValueChange,
                    onApplyRawJson = onApplyRawJson,
                    onSave = onSaveConfig,
                    onReset = onResetConfig,
                    onImport = onPickConfig,
                    onTestProvider = onTestProvider,
                    onFetchModels = onFetchModels,
                    onSelectModel = onSelectModel,
                    onCloseModels = onCloseModels,
                )
                else -> LogsScreen(
                    state = state,
                    modifier = Modifier.padding(padding),
                    onRefresh = onRefreshLogs,
                    onClear = onClearLogs,
                )
            }
        }
    }

    if (showSupport) {
        AlertDialog(
            onDismissRequest = { showSupport = false },
            shape = RoundedCornerShape(28.dp),
            title = { Text("Support AI-Hints", style = MaterialTheme.typography.headlineSmall) },
            text = {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .verticalScroll(rememberScrollState()),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    AndroidView(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(72.dp),
                        factory = { viewContext ->
                            WebView(viewContext).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                isVerticalScrollBarEnabled = false
                                isHorizontalScrollBarEnabled = false
                                setBackgroundColor(android.graphics.Color.TRANSPARENT)
                                webViewClient = object : WebViewClient() {
                                    override fun shouldOverrideUrlLoading(
                                        view: WebView,
                                        request: WebResourceRequest,
                                    ): Boolean {
                                        val uri = request.url
                                        val host = uri.host?.lowercase()
                                        if (uri.scheme == "https" && (host == "ko-fi.com" || host == "www.ko-fi.com")) {
                                            runCatching {
                                                viewContext.startActivity(
                                                    Intent(Intent.ACTION_VIEW, uri)
                                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                                )
                                            }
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
                    Text(
                        "Support is optional and helps with ongoing development.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    listOf("UPI" to "UPI.jpg", "Bitcoin" to "BTC.jpg", "Ethereum" to "ETH.jpg").forEach { (label, file) ->
                        var image by remember(file) { mutableStateOf<Bitmap?>(null) }
                        LaunchedEffect(file) {
                            image = withContext(Dispatchers.IO) {
                                runCatching {
                                    context.assets.open("Support/$file").use { BitmapFactory.decodeStream(it) }
                                }.getOrNull()
                            }
                        }
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(20.dp),
                            color = MaterialTheme.colorScheme.surfaceContainerLow,
                        ) {
                            Column(
                                modifier = Modifier.padding(12.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Text(label, style = MaterialTheme.typography.titleSmall)
                                val qrImage = image
                                if (qrImage != null) {
                                    Image(
                                        bitmap = qrImage.asImageBitmap(),
                                        contentDescription = "$label support QR code",
                                        modifier = Modifier.fillMaxWidth(),
                                        contentScale = ContentScale.FillWidth,
                                    )
                                }
                            }
                        }
                    }
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp),
                        color = MaterialTheme.colorScheme.surfaceContainerHigh,
                    ) {
                        Column(
                            modifier = Modifier.padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Text(
                                "UPI address: athulkrishnasv2015-2@okhdfcbank",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                            )
                            Text(
                                "BTC: bc1qrrek3m7sr33qujjrktj949wav6mehdsk057cfx",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                            )
                            Text(
                                "ETH: 0xce6899e4903EcB08bE5Be65E44549fadC3F45D27",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                            )
                        }
                    }
                }
            },
            confirmButton = {
                FilledTonalButton(onClick = { showSupport = false }, shape = CircleShape) {
                    Text("Close")
                }
            },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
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
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            item {
                ExpressiveHeroCard(
                    title = if (state.bridgeRunning) "Bridge active" else "Bridge stopped",
                    subtitle = "127.0.0.1:${state.bridgePort} · Serves AI-Hints to AnkiDroid",
                    icon = Icons.Rounded.Hub,
                    positive = state.bridgeRunning,
                    badgeText = if (state.bridgeRunning) "Running" else "Offline",
                ) {
                    ActionRow {
                        if (state.bridgeRunning) {
                            Button(
                                onClick = onRestartBridge,
                                shape = CircleShape,
                            ) {
                                Icon(Icons.Rounded.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.size(6.dp))
                                Text("Restart")
                            }
                            FilledTonalButton(
                                onClick = onStopBridge,
                                shape = CircleShape,
                            ) {
                                Icon(Icons.Rounded.Stop, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.size(6.dp))
                                Text("Stop")
                            }
                        } else {
                            Button(
                                onClick = onStartBridge,
                                shape = CircleShape,
                            ) {
                                Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.size(6.dp))
                                Text("Start bridge")
                            }
                        }
                        FilledTonalButton(
                            onClick = onOpenAnkiDroid,
                            shape = CircleShape,
                        ) {
                            Icon(Icons.AutoMirrored.Rounded.OpenInNew, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Open AnkiDroid")
                        }
                    }
                }
            }

            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    MetricTile(
                        value = if (total > 0) "$installed / $total" else "—",
                        label = "Templates ready",
                        modifier = Modifier.weight(1f),
                        containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.65f),
                        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
                    )
                    MetricTile(
                        value = "${keys.size}",
                        label = if (provider.isNotBlank()) "Keys · $provider" else "Configured keys",
                        modifier = Modifier.weight(1f),
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer.copy(alpha = 0.65f),
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                    )
                }
            }

            item {
                SectionCard(
                    title = "AnkiDroid connection",
                    subtitle = "Exposes notes, tags, search, and card templates.",
                    icon = Icons.Rounded.Link,
                    iconContainerColor = if (state.backend.available) {
                        MaterialTheme.colorScheme.secondaryContainer
                    } else {
                        MaterialTheme.colorScheme.errorContainer
                    },
                    iconTint = if (state.backend.available) {
                        MaterialTheme.colorScheme.onSecondaryContainer
                    } else {
                        MaterialTheme.colorScheme.onErrorContainer
                    },
                ) {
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
                        ActionRow {
                            Button(onClick = onRequestAnkiPermission, shape = CircleShape) {
                                Text("Grant API access")
                            }
                        }
                    } else {
                        val caps = state.backend.capabilities.sorted()
                        if (caps.isNotEmpty()) {
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                caps.forEach { cap -> InfoChip(cap) }
                            }
                        } else {
                            InfoChip("notes only")
                        }
                    }
                }
            }

            item {
                SectionCard(
                    title = "Add-on core",
                    subtitle = "Bundled renderer and AI engine, synced from the desktop add-on.",
                    icon = Icons.Rounded.AutoAwesome,
                    iconContainerColor = MaterialTheme.colorScheme.primaryContainer,
                    iconTint = MaterialTheme.colorScheme.onPrimaryContainer,
                ) {
                    KeyValue("Version", state.addonVersion.ifBlank { "—" }, mono = true)
                    KeyValue("Provider", provider.ifBlank { "—" })
                    KeyValue("Model", model.ifBlank { "—" }, mono = true)
                    if (keys.isNotEmpty()) {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            keys.forEach { key -> InfoChip(key) }
                        }
                    } else {
                        KeyValue("API keys", "none")
                    }
                    ActionRow {
                        FilledTonalButton(onClick = onPickConfig, shape = CircleShape) {
                            Icon(Icons.Rounded.UploadFile, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Import meta.json")
                        }
                        FilledTonalButton(onClick = onSettings, shape = CircleShape) {
                            Icon(Icons.Rounded.Settings, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Settings")
                        }
                        var confirmStopAll by rememberSaveable { mutableStateOf(false) }
                        OutlinedButton(
                            onClick = { confirmStopAll = true },
                            shape = CircleShape,
                            colors = ButtonDefaults.outlinedButtonColors(
                                contentColor = MaterialTheme.colorScheme.error,
                            ),
                        ) {
                            Icon(Icons.Rounded.Dangerous, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Stop all AI work")
                        }
                        if (confirmStopAll) {
                            AlertDialog(
                                onDismissRequest = { confirmStopAll = false },
                                shape = RoundedCornerShape(28.dp),
                                title = { Text("Stop all AI work?") },
                                text = { Text("This cancels every active generation and pauses or stops any running batch job.") },
                                confirmButton = {
                                    Button(
                                        onClick = { confirmStopAll = false; onStopAll() },
                                        shape = CircleShape,
                                        colors = ButtonDefaults.buttonColors(
                                            containerColor = MaterialTheme.colorScheme.error,
                                            contentColor = MaterialTheme.colorScheme.onError,
                                        ),
                                    ) { Text("Stop all") }
                                },
                                dismissButton = {
                                    TextButton(onClick = { confirmStopAll = false }, shape = CircleShape) { Text("Cancel") }
                                },
                            )
                        }
                    }
                }
            }

            item {
                SectionCard(
                    title = "Card templates",
                    subtitle = "$installed of $total note types have the AI-Hints block.",
                    icon = Icons.Rounded.Layers,
                ) {
                    ActionRow {
                        Button(onClick = onInstallTemplates, shape = CircleShape) {
                            Icon(Icons.Rounded.Download, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Install / repair")
                        }
                        var confirmRemoveAll by rememberSaveable { mutableStateOf(false) }
                        OutlinedButton(onClick = { confirmRemoveAll = true }, shape = CircleShape) {
                            Icon(Icons.Rounded.DeleteOutline, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.size(6.dp))
                            Text("Remove")
                        }
                        if (confirmRemoveAll) {
                            AlertDialog(
                                onDismissRequest = { confirmRemoveAll = false },
                                shape = RoundedCornerShape(28.dp),
                                title = { Text("Remove all AI-Hints templates?") },
                                text = { Text("Removes the AI-Hints block from every note type. This triggers a full AnkiWeb sync.") },
                                confirmButton = {
                                    Button(
                                        onClick = { confirmRemoveAll = false; onRemoveTemplates() },
                                        shape = CircleShape,
                                        colors = ButtonDefaults.buttonColors(
                                            containerColor = MaterialTheme.colorScheme.error,
                                            contentColor = MaterialTheme.colorScheme.onError,
                                        ),
                                    ) { Text("Remove") }
                                },
                                dismissButton = {
                                    TextButton(onClick = { confirmRemoveAll = false }, shape = CircleShape) { Text("Cancel") }
                                },
                            )
                        }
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
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        ExpandableHeader(
                            title = "Note types",
                            subtitle = "$installed of $total installed",
                            expanded = expanded,
                            onToggle = { expanded = !expanded },
                        )
                        AnimatedVisibility(
                            visible = expanded,
                            enter = expandVertically() + fadeIn(),
                            exit = shrinkVertically() + fadeOut(),
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                state.templates.forEach { modelItem ->
                                    TemplateRow(
                                        model = modelItem,
                                        onInstallModel = { onInstallModel(modelItem.id) },
                                        onRemoveModel = { onRemoveModel(modelItem.id) },
                                    )
                                }
                            }
                        }
                    }
                }
            }

            item { Spacer(Modifier.height(12.dp)) }
        }
    }
}

@Composable
private fun TemplateRow(
    model: ModelTemplates,
    onInstallModel: () -> Unit,
    onRemoveModel: () -> Unit,
) {
    SectionCard(
        title = model.name,
        subtitle = if (model.isCloze) "Cloze note type" else "Standard note type",
        containerColor = MaterialTheme.colorScheme.surfaceContainer,
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            StatusPill(if (model.installed) "Installed" else "Missing", model.installed)
            if (model.bridge) {
                StatusPill("Bridge JS", true)
            }
        }
        ActionRow {
            FilledTonalButton(onClick = onInstallModel, shape = CircleShape) {
                Text("Install / repair")
            }
            var confirmRemoveModel by rememberSaveable(model.id) { mutableStateOf(false) }
            OutlinedButton(onClick = { confirmRemoveModel = true }, shape = CircleShape) {
                Text("Remove")
            }
            if (confirmRemoveModel) {
                AlertDialog(
                    onDismissRequest = { confirmRemoveModel = false },
                    shape = RoundedCornerShape(28.dp),
                    title = { Text("Remove from ${model.name}?") },
                    text = { Text("Removes the AI-Hints block from all templates in ${model.name}.") },
                    confirmButton = {
                        Button(
                            onClick = { confirmRemoveModel = false; onRemoveModel() },
                            shape = CircleShape,
                            colors = ButtonDefaults.buttonColors(
                                containerColor = MaterialTheme.colorScheme.error,
                                contentColor = MaterialTheme.colorScheme.onError,
                            ),
                        ) { Text("Remove") }
                    },
                    dismissButton = {
                        TextButton(onClick = { confirmRemoveModel = false }, shape = CircleShape) { Text("Cancel") }
                    },
                )
            }
        }
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            model.templates.forEach { template ->
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            "${template.ord + 1}. ${template.name}",
                            modifier = Modifier.weight(1f),
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.Medium,
                        )
                        Text(
                            template.side,
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        StatusPill(if (template.installed) "ok" else "—", template.installed)
                    }
                }
            }
        }
    }
}
