package dev.aihints.companion.ui

import android.app.Application
import android.content.ContentResolver
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.aihints.companion.AiHintsApp
import dev.aihints.companion.anki.BackendStatus
import dev.aihints.companion.core.AppLog
import dev.aihints.companion.core.toDeepMap
import dev.aihints.companion.core.toJsonObject
import dev.aihints.companion.service.BridgeService
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

data class SchemaKey(
    val key: String,
    val widget: String,
    val group: String,
    val section: String,
    val description: String,
    val default: Any?,
)

data class TemplateState(
    val ord: Int,
    val name: String,
    val side: String,
    val installed: Boolean,
    val bridge: Boolean,
)

data class ModelTemplates(
    val id: Long,
    val name: String,
    val isCloze: Boolean,
    val installed: Boolean,
    val bridge: Boolean,
    val templates: List<TemplateState>,
)

data class BatchState(
    val running: Boolean = false,
    val paused: Boolean = false,
    val done: Int = 0,
    val total: Int = 0,
    val ok: Int = 0,
    val failed: Int = 0,
    val skipped: Int = 0,
    val error: String? = null,
    val current: Long? = null,
)

data class LogRow(
    val id: Long,
    val text: String,
)

data class UiState(
    val loading: Boolean = true,
    val bridgeRunning: Boolean = false,
    val bridgePort: Int = 8766,
    val backend: BackendStatus = BackendStatus(),
    val addonVersion: String = "",
    val config: Map<String, Any?> = emptyMap(),
    val schema: List<SchemaKey> = emptyList(),
    val templates: List<ModelTemplates> = emptyList(),
    val batch: BatchState? = null,
    val logs: List<LogRow> = emptyList(),
    val message: String? = null,
    val error: String? = null,
    val fetchedProvider: String = "",
    val fetchedModels: List<String> = emptyList(),
    val fetchingModels: Boolean = false,
)

class AppViewModel(app: Application) : AndroidViewModel(app) {

    private val graph = (app as AiHintsApp).graph
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    private var batchPollJob: Job? = null
    private var refreshLogsJob: Job? = null
    private var nextLogId = 1L
    private var lastLogRows: List<LogRow> = emptyList()

    private suspend fun safePyJson(function: String, vararg args: Any?): Result<JSONObject> =
        withContext(Dispatchers.IO) {
            try {
                Result.success(JSONObject(graph.py.call(function, *args)))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                AppLog.e("Python IPC $function failed", e)
                Result.failure(e)
            }
        }

    init {
        loadSchema()
        refresh()
    }

    // --------------------------------------------------------------- loading
    fun refresh() {
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    graph.py.ensureStarted()
                    graph.backend.invalidate()
                    val backend = graph.backend.status()
                    val configJson = JSONObject(graph.py.call("get_config"))
                    val templatesJson = JSONObject(graph.py.call("template_status", graph.prefs.bridgePort, graph.prefs.bridgeSecret))
                    val batchJson = JSONObject(graph.py.call("batch_status"))
                    Triple(backend, configJson, templatesJson) to batchJson
                }
            }
            result.onFailure { e ->
                if (e is CancellationException) throw e
                AppLog.e("Refresh failed", e)
                _state.update {
                    it.copy(
                        loading = false,
                        bridgeRunning = graph.bridgeRunning,
                        bridgePort = graph.prefs.bridgePort,
                        error = e.message ?: "Refresh failed",
                    )
                }
                return@launch
            }
            val (triple, batchJson) = result.getOrThrow()
            val (backend, configJson, templatesJson) = triple
            val parsedBatch = parseBatch(batchJson.optJSONObject("state"))
            _state.update {
                it.copy(
                    loading = false,
                    bridgeRunning = graph.bridgeRunning,
                    bridgePort = graph.prefs.bridgePort,
                    backend = backend,
                    addonVersion = graph.py.addonVersion,
                    config = configJson.optJSONObject("config")?.toDeepMap() ?: emptyMap(),
                    templates = parseTemplates(templatesJson),
                    batch = parsedBatch,
                    error = if (graph.py.lastError != null && !graph.py.ready) graph.py.lastError else null,
                )
            }
            if (parsedBatch?.running == true && !parsedBatch.paused) pollBatch()
        }
    }

    private fun loadSchema() {
        viewModelScope.launch {
            val keys = withContext(Dispatchers.IO) {
                try {
                    val text = graph.appContext.assets.open("config_schema.json")
                        .bufferedReader().use { it.readText() }
                    val array = JSONObject(text).optJSONArray("keys") ?: JSONArray()
                    (0 until array.length()).map { i ->
                        val obj = array.getJSONObject(i)
                        SchemaKey(
                            key = obj.optString("key"),
                            widget = obj.optString("widget", "text"),
                            group = obj.optString("group", "Other"),
                            section = obj.optString("section", "Other"),
                            description = obj.optString("description", ""),
                            default = obj.opt("default"),
                        )
                    }
                } catch (e: Exception) {
                    AppLog.e("Config schema missing", e)
                    emptyList()
                }
            }
            _state.value = _state.value.copy(schema = keys)
        }
    }

    private fun parseTemplates(json: JSONObject): List<ModelTemplates> {
        val models = json.optJSONArray("models") ?: return emptyList()
        return (0 until models.length()).map { i ->
            val model = models.getJSONObject(i)
            val tpls = model.optJSONArray("templates") ?: JSONArray()
            ModelTemplates(
                id = model.optLong("id"),
                name = model.optString("name"),
                isCloze = model.optBoolean("isCloze"),
                installed = model.optBoolean("installed"),
                bridge = model.optBoolean("bridge"),
                templates = (0 until tpls.length()).map { j ->
                    val t = tpls.getJSONObject(j)
                    TemplateState(
                        ord = t.optInt("ord"),
                        name = t.optString("name"),
                        side = t.optString("side"),
                        installed = t.optBoolean("installed"),
                        bridge = t.optBoolean("bridge"),
                    )
                },
            )
        }
    }

    private fun parseBatch(obj: JSONObject?): BatchState? {
        if (obj == null) return null
        return BatchState(
            running = obj.optBoolean("running"),
            paused = obj.optBoolean("paused"),
            done = obj.optInt("done"),
            total = obj.optInt("total"),
            ok = obj.optInt("ok"),
            failed = obj.optInt("failed"),
            skipped = obj.optInt("skipped"),
            error = obj.optString("error").takeIf { it.isNotBlank() && it != "null" },
            current = obj.optLong("current", -1).takeIf { it > 0 },
        )
    }

    // -------------------------------------------------------------- mutations
    fun setValue(key: String, value: Any?) {
        _state.update { current ->
            val config = LinkedHashMap(current.config)
            config[key] = value
            current.copy(config = config, message = null, error = null)
        }
    }

    fun saveConfig() {
        viewModelScope.launch {
            val payload = try {
                _state.value.config.toJsonObject().toString()
            } catch (e: Exception) {
                _state.update { it.copy(error = e.message ?: "Invalid settings") }
                return@launch
            }
            val result = safePyJson("set_config", payload).getOrElse { e ->
                _state.update { it.copy(error = e.message ?: "Save failed") }
                return@launch
            }
            if (result.optBoolean("ok")) {
                _state.update { current ->
                    current.copy(
                        message = "Settings saved",
                        error = null,
                        config = result.optJSONObject("config")?.toDeepMap() ?: current.config,
                    )
                }
            } else {
                _state.update { it.copy(error = result.optString("error", "Save failed")) }
            }
        }
    }

    fun resetConfig() {
        viewModelScope.launch {
            val result = safePyJson("reset_config").getOrElse { e ->
                _state.update { it.copy(error = e.message ?: "Reset failed") }
                return@launch
            }
            if (result.optBoolean("ok")) {
                _state.update {
                    it.copy(
                        message = "Reset to add-on defaults",
                        error = null,
                        config = result.optJSONObject("config")?.toDeepMap() ?: emptyMap(),
                    )
                }
            } else {
                _state.update { it.copy(error = result.optString("error", "Reset failed")) }
            }
        }
    }

    fun replaceConfig(rawJson: String) {
        viewModelScope.launch {
            val parsed = try {
                JSONObject(rawJson).toDeepMap()
            } catch (e: Exception) {
                _state.update { it.copy(error = e.message ?: "Invalid JSON") }
                return@launch
            }
            val payload = try {
                parsed.toJsonObject().toString()
            } catch (e: Exception) {
                _state.update { it.copy(error = e.message ?: "Invalid JSON") }
                return@launch
            }
            val result = safePyJson("set_config", payload).getOrElse { e ->
                _state.update { it.copy(error = e.message ?: "Save failed") }
                return@launch
            }
            if (result.optBoolean("ok")) {
                _state.update {
                    it.copy(
                        message = "Settings saved",
                        error = null,
                        config = result.optJSONObject("config")?.toDeepMap() ?: parsed,
                    )
                }
            } else {
                _state.update { it.copy(error = result.optString("error", "Save failed")) }
            }
        }
    }

    fun importConfigFromUri(resolver: ContentResolver, uri: Uri) {
        viewModelScope.launch {
            val read = withContext(Dispatchers.IO) {
                runCatching {
                    resolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() }
                        ?: error("could not open $uri")
                }
            }
            read.onSuccess { importConfig(it) }
                .onFailure { e ->
                    AppLog.e("Config import failed", e)
                    _state.value = _state.value.copy(
                        error = "Could not read that file: ${e.message ?: e.javaClass.simpleName}",
                    )
                }
        }
    }

    fun importConfig(text: String) {
        viewModelScope.launch {
            val result = safePyJson("import_config", text).getOrElse { e ->
                _state.update { it.copy(error = e.message ?: "Import failed") }
                return@launch
            }
            if (result.optBoolean("ok")) {
                val providers = result.optJSONArray("providersWithKeys")
                val names = (0 until (providers?.length() ?: 0)).map { providers!!.optString(it) }
                _state.value = _state.value.copy(
                    message = buildString {
                        append("Imported ${result.optInt("imported")} config entries")
                        if (names.isNotEmpty()) append(" · keys: ${names.joinToString(", ")}")
                        if (result.optBoolean("advancedFallbackEnabled")) {
                            append(" · advanced fallback: ${result.optInt("advancedFallbackRows")} enabled")
                        }
                    },
                    config = result.optJSONObject("config")?.toDeepMap() ?: _state.value.config,
                )
            } else {
                _state.value = _state.value.copy(error = result.optString("error", "Import failed"))
            }
        }
    }

    fun exportConfig(): String = _state.value.config.toJsonObject().toString(2)

    fun installTemplates(modelId: Long? = null) {
        viewModelScope.launch {
            _state.value = _state.value.copy(message = "Installing template blocks…")
            val result = withContext(Dispatchers.IO) {
                try {
                    JSONObject(
                        graph.py.call(
                            "install_templates",
                            graph.prefs.bridgePort,
                            modelId ?: -1L,
                            graph.prefs.bridgeSecret
                        )
                    )
                } catch (e: Exception) {
                    JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName)
                }
            }
            if (result.optBoolean("ok")) {
                val templates = safePyJson("template_status", graph.prefs.bridgePort, graph.prefs.bridgeSecret)
                    .map { parseTemplates(it) }
                    .getOrElse { _state.value.templates }
                _state.update {
                    it.copy(
                        message = "Updated ${result.optInt("changedModels")} note type(s)",
                        error = null,
                        templates = templates,
                    )
                }
            } else {
                _state.update { it.copy(error = result.optString("error", "Install failed")) }
            }
        }
    }

    fun removeTemplates(modelId: Long? = null) {
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                try {
                    JSONObject(
                        graph.py.call(
                            "remove_templates",
                            modelId ?: -1L
                        )
                    )
                } catch (e: Exception) {
                    JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName)
                }
            }
            if (result.optBoolean("ok")) {
                val templates = safePyJson("template_status", graph.prefs.bridgePort, graph.prefs.bridgeSecret)
                    .map { parseTemplates(it) }
                    .getOrElse { _state.value.templates }
                _state.update {
                    it.copy(
                        message = "Removed from ${result.optInt("changedModels")} note type(s)",
                        error = null,
                        templates = templates,
                    )
                }
            } else {
                _state.update { it.copy(error = result.optString("error", "Remove failed")) }
            }
        }
    }

    // ------------------------------------------------------------ collection ops
    /** Skip / unskip / clear every card matching an Anki search (desktop browser menu parity). */
    fun bulkAction(query: String, action: String, limit: Int) {
        val label = when (action) {
            "skip" -> "Skipped"
            "unskip" -> "Unskipped"
            "clear" -> "Cleared"
            "tag_hinted" -> "Tagged"
            else -> action
        }
        viewModelScope.launch {
            _state.value = _state.value.copy(message = "$label: working…", error = null)
            val result = withContext(Dispatchers.IO) {
                try {
                    JSONObject(graph.py.call("bulk_action", query, action, limit))
                } catch (e: Exception) {
                    JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName)
                }
            }
            if (result.optBoolean("ok")) {
                val failed = result.optInt("failed")
                _state.value = _state.value.copy(
                    message = "$label ${result.optInt("changed")} of ${result.optInt("total")} card(s)" +
                        if (failed > 0) " · $failed failed" else "",
                    error = result.optJSONArray("errors")
                        ?.takeIf { it.length() > 0 }
                        ?.optString(0)
                        ?.takeIf { it.isNotBlank() },
                )
            } else {
                _state.value = _state.value.copy(
                    error = result.optString("error", "$label failed"),
                )
            }
        }
    }

    // ------------------------------------------------------------------ models
    fun fetchModels(provider: String) {
        if (provider.isBlank()) {
            _state.value = _state.value.copy(error = "Choose a provider first")
            return
        }
        viewModelScope.launch {
            _state.value = _state.value.copy(
                fetchingModels = true,
                fetchedProvider = provider,
                fetchedModels = emptyList(),
                error = null,
            )
            val result = withContext(Dispatchers.IO) {
                try {
                    JSONObject(graph.py.call("fetch_models", provider))
                } catch (e: Exception) {
                    JSONObject().put("ok", false).put("error", e.message ?: e.javaClass.simpleName)
                }
            }
            val models = result.optJSONArray("models")
            val names = (0 until (models?.length() ?: 0)).map { models!!.optString(it) }
                .filter { it.isNotBlank() }
            _state.value = _state.value.copy(
                fetchingModels = false,
                fetchedModels = names,
                message = if (result.optBoolean("ok")) {
                    "${names.size} model(s) for $provider"
                } else null,
                error = if (result.optBoolean("ok")) null else result.optString("error", "Fetch failed"),
            )
        }
    }

    fun closeFetchedModels() {
        _state.value = _state.value.copy(fetchedProvider = "", fetchedModels = emptyList())
    }

    fun selectModel(provider: String, model: String) {
        val models = LinkedHashMap<String, Any?>()
        (_state.value.config["models"] as? Map<*, *>)?.forEach { (key, value) ->
            if (key != null) models[key.toString()] = value
        }
        models[provider] = model
        setValue("models", models)
        closeFetchedModels()
        saveConfig()
    }

    // ------------------------------------------------------------------ batch
    fun startBatch(query: String, limit: Int, provider: String, model: String, skipExisting: Boolean) {
        viewModelScope.launch {
            val payload = JSONObject()
                .put("query", query)
                .put("limit", limit.coerceAtLeast(0))
                .put("provider", provider)
                .put("model", model)
                .put("skipExisting", skipExisting)
                .toString()
            val result = safePyJson("batch_start", payload).getOrElse { e ->
                _state.update { it.copy(error = e.message ?: "Batch failed") }
                return@launch
            }
            if (!result.optBoolean("ok")) {
                _state.update { it.copy(error = result.optString("error", "Batch failed")) }
                return@launch
            }
            pollBatch()
        }
    }

    private suspend fun fetchBatchOnce(): BatchState? {
        val json = safePyJson("batch_status").getOrNull() ?: return _state.value.batch
        val batch = parseBatch(json.optJSONObject("state"))
        _state.update { it.copy(batch = batch) }
        return batch
    }

    private fun pollBatch() {
        if (batchPollJob?.isActive == true) return
        batchPollJob = viewModelScope.launch {
            while (true) {
                val batch = fetchBatchOnce()
                if (batch == null || !batch.running || batch.paused) break
                delay(700)
            }
        }
    }

    fun pauseBatch() = viewModelScope.launch {
        safePyJson("batch_pause")
        batchPollJob?.cancel()
        fetchBatchOnce()
    }

    fun resumeBatch() = viewModelScope.launch {
        safePyJson("batch_resume")
        pollBatch()
    }

    fun cancelBatch() = viewModelScope.launch {
        safePyJson("batch_cancel")
        pollBatch()
    }

    fun stopAll() {
        viewModelScope.launch {
            safePyJson("cancel_all")
            _state.update { it.copy(message = "Stopped all AI work", error = null) }
            fetchBatchOnce()
        }
    }

    // ------------------------------------------------------------------ bridge
    fun restartBridge() {
        viewModelScope.launch {
            val ok = withContext(Dispatchers.IO) { graph.restartBridge() }
            _state.value = _state.value.copy(
                bridgeRunning = graph.bridgeRunning,
                message = if (ok) "Bridge restarted" else null,
                error = if (ok) null else graph.bridgeError,
            )
        }
    }

    fun stopBridge() {
        BridgeService.stop(graph.appContext)
        viewModelScope.launch {
            withContext(Dispatchers.IO) { graph.stopBridge() }
            _state.value = _state.value.copy(bridgeRunning = false, message = "Bridge stopped")
        }
    }

    fun startBridge() {
        runCatching { BridgeService.start(graph.appContext) }
            .onFailure { e ->
                AppLog.e("Could not start bridge service", e)
                _state.update { it.copy(error = e.message ?: "Could not start bridge") }
                return
            }
        viewModelScope.launch {
            delay(600)
            refresh()
        }
    }

    // -------------------------------------------------------------------- logs
    fun refreshLogs() {
        refreshLogsJob?.cancel()
        refreshLogsJob = viewModelScope.launch {
            val fileResult = safePyJson("logs_tail", 2000)
            val fileLines = fileResult.map { json ->
                val arr = json.optJSONArray("lines") ?: JSONArray()
                (0 until arr.length()).map { arr.optString(it).trimEnd() }
            }.getOrElse { emptyList() }
            val live = AppLog.entries.value.map { it.format() }
            val prev = lastLogRows
            val nextRows = withContext(Dispatchers.Default) {
                val fileSet = fileLines.toHashSet()
                val merged = (live.filterNot { it in fileSet } + fileLines).takeLast(2000)
                if (merged.size == prev.size && merged.indices.all { merged[it] == prev[it].text }) {
                    null
                } else {
                    reconcileLogRows(prev, merged)
                }
            } ?: return@launch
            lastLogRows = nextRows
            _state.update { it.copy(logs = nextRows) }
        }
    }

    private fun reconcileLogRows(prev: List<LogRow>, merged: List<String>): List<LogRow> {
        if (prev.isEmpty()) {
            return merged.map { LogRow(nextLogId++, it) }
        }
        // Find the longest suffix of `prev` that matches a prefix of `merged`.
        val maxShift = prev.size
        for (shift in 0..maxShift) {
            val overlap = (prev.size - shift).coerceAtMost(merged.size)
            if (overlap <= 0) break
            var matched = true
            for (i in 0 until overlap) {
                if (prev[shift + i].text != merged[i]) {
                    matched = false
                    break
                }
            }
            if (matched) {
                val out = ArrayList<LogRow>(merged.size)
                for (i in 0 until overlap) out.add(prev[shift + i])
                for (i in overlap until merged.size) out.add(LogRow(nextLogId++, merged[i]))
                return out
            }
        }
        return merged.map { LogRow(nextLogId++, it) }
    }

    fun clearLogs() {
        viewModelScope.launch {
            safePyJson("clear_logs")
            AppLog.clear()
            lastLogRows = emptyList()
            _state.update { it.copy(logs = emptyList(), message = "Logs cleared", error = null) }
        }
    }

    fun consumeMessage() {
        _state.update { it.copy(message = null, error = null) }
    }

    fun testProvider(provider: String, model: String) {
        viewModelScope.launch {
            _state.update { it.copy(message = "Testing $provider…", error = null) }
            val result = safePyJson("test_provider", provider, model).getOrElse { e ->
                _state.update { it.copy(error = "$provider failed: ${e.message ?: "unknown"}") }
                return@launch
            }
            _state.update {
                if (result.optBoolean("ok")) {
                    it.copy(message = "$provider responded with usable hints", error = null)
                } else {
                    it.copy(error = "$provider failed: ${result.optString("error", "unknown")}")
                }
            }
        }
    }
}
