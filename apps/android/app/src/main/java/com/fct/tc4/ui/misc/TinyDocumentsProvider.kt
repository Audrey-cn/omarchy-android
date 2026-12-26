// TinyDocumentsProvider.kt -- This file is part of tiny_container.
//
// Copyright (C) 2026 Caten Hu
//
// Tiny Container is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published
// by the Free Software Foundation, either version 3 of the License,
// or any later version.
//
// Tiny Container is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty
// of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
// See the GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see http://www.gnu.org/licenses/.

package com.fct.tc4.ui.misc

import android.content.res.AssetFileDescriptor
import android.database.Cursor
import android.database.MatrixCursor
import android.graphics.Point
import android.os.CancellationSignal
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract.Document
import android.provider.DocumentsContract.Root
import android.provider.DocumentsProvider
import android.webkit.MimeTypeMap
import com.fct.tc4.R
import com.fct.tc4.SystemMaintenance
import com.fct.tc4.ui.misc.TinyDocumentTree.Companion.CONTAINERS
import com.fct.tc4.ui.misc.TinyDocumentTree.Companion.PUBLIC
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.util.ArrayDeque

/**
 * SAF DocumentsProvider，将已安装容器和公共文件夹暴露给系统文件管理器。
 *
 * 暴露两个根：
 * - containers : dataDir 下的每个已安装容器根文件系统
 * - public     : filesDir/public 跨容器共享目录
 *
 * Document ID 格式: "rootType:relativePath"
 * - containers:xfce/etc/passwd → dataDir/xfce/etc/passwd
 * - public:downloads/a.png     → filesDir/public/downloads/a.png
 */
class TinyDocumentsProvider : DocumentsProvider() {

    companion object {
        private const val ALL_MIME_TYPES = "*/*"

        private val DEFAULT_ROOT_PROJECTION = arrayOf(
            Root.COLUMN_ROOT_ID, Root.COLUMN_MIME_TYPES, Root.COLUMN_FLAGS,
            Root.COLUMN_ICON, Root.COLUMN_TITLE, Root.COLUMN_SUMMARY,
            Root.COLUMN_DOCUMENT_ID, Root.COLUMN_AVAILABLE_BYTES
        )

        private val DEFAULT_DOCUMENT_PROJECTION = arrayOf(
            Document.COLUMN_DOCUMENT_ID, Document.COLUMN_MIME_TYPE,
            Document.COLUMN_DISPLAY_NAME, Document.COLUMN_LAST_MODIFIED,
            Document.COLUMN_FLAGS, Document.COLUMN_SIZE
        )
    }

    // ── 路径基础 ──────────────────────────────────

    private val dataDir by lazy { context!!.dataDir.canonicalFile }
    private val publicDir by lazy {
        val files = File(dataDir, "files")
        File(files, "public").apply {
            // SAF may be the first caller, before any container has launched.
            if (context!!.filesDir.canonicalFile == files) mkdir()
        }
    }
    private val tree by lazy {
        val reserved = context!!.resources.getStringArray(R.array.tc4_container_code_denylist)
            .map { Regex(it, RegexOption.IGNORE_CASE) }
        TinyDocumentTree(dataDir, publicDir, { Global.installedContainers }, reserved,
            SystemMaintenance::acquireDocumentAccess)
    }

    override fun onCreate(): Boolean = true

    override fun queryRoots(projection: Array<out String>?): Cursor {
        val result = MatrixCursor(projection ?: DEFAULT_ROOT_PROJECTION)

        val ctx = context!!
        result.addRoot(CONTAINERS, ctx.getString(R.string.tc4_documents_root_containers_label),
            ctx.getString(R.string.tc4_documents_root_containers),
            Root.FLAG_SUPPORTS_SEARCH or Root.FLAG_SUPPORTS_IS_CHILD,
            "$CONTAINERS:", dataDir.freeSpace)

        result.addRoot(PUBLIC, ctx.getString(R.string.tc4_documents_root_public_label),
            ctx.getString(R.string.tc4_documents_root_public),
            Root.FLAG_SUPPORTS_CREATE or Root.FLAG_SUPPORTS_SEARCH or Root.FLAG_SUPPORTS_IS_CHILD,
            "$PUBLIC:", dataDir.freeSpace)

        return result
    }

    override fun queryDocument(documentId: String, projection: Array<out String>?): Cursor {
        val result = MatrixCursor(projection ?: DEFAULT_DOCUMENT_PROJECTION)
        tree.access(documentId) { includeFile(result, it) }
        return result
    }

    override fun queryChildDocuments(
        parentDocumentId: String, projection: Array<out String>?, sortOrder: String?
    ): Cursor {
        val result = MatrixCursor(projection ?: DEFAULT_DOCUMENT_PROJECTION)
        tree.access(parentDocumentId) { parent ->
            if (parent.virtual) tree.eachGuest { includeFile(result, it) }
            else parent.children().forEach { includeFile(result, it) }
        }
        return result
    }

    override fun openDocument(
        documentId: String, mode: String, signal: CancellationSignal?
    ): ParcelFileDescriptor {
        signal?.throwIfCanceled()
        return TinyDocumentFile.open(context!!, tree, documentId, ParcelFileDescriptor.parseMode(mode))
    }

    override fun getDocumentType(documentId: String): String =
        tree.access(documentId) { getMimeType(it.file) }

    override fun openDocumentThumbnail(
        documentId: String, sizeHint: Point?, signal: CancellationSignal?
    ): AssetFileDescriptor {
        val file = openDocument(documentId, "r", signal)
        return AssetFileDescriptor(file, 0, AssetFileDescriptor.UNKNOWN_LENGTH)
    }

    override fun querySearchDocuments(
        rootId: String, query: String, projection: Array<out String>?
    ): Cursor {
        val result = MatrixCursor(projection ?: DEFAULT_DOCUMENT_PROJECTION)
        fun search(start: TinyDocumentTree.Entry) {
            val pending = ArrayDeque<TinyDocumentTree.Entry>()
            pending.add(start)
            while (pending.isNotEmpty() && result.count < 50) {
                val entry = pending.removeFirst()
                if (entry.file.isDirectory) {
                    entry.children().forEach { pending.add(it) }
                } else if (entry.file.name.contains(query, ignoreCase = true)) {
                    includeFile(result, entry)
                }
            }
        }
        tree.access(rootId) { root ->
            if (root.virtual) tree.eachGuest(::search) else search(root)
        }
        return result
    }

    override fun isChildDocument(parentDocumentId: String, documentId: String): Boolean =
        tree.isChild(parentDocumentId, documentId)

    override fun createDocument(
        parentDocumentId: String, mimeType: String, displayName: String
    ): String = tree.access(parentDocumentId) { parent ->
        if (parent.virtual || !parent.file.isDirectory) {
            throw UnsupportedOperationException(context!!.getString(R.string.tc4_documents_error_create))
        }
        var target = parent.child(displayName)
        var suffix = 2
        while (Files.exists(target.file.toPath(), NOFOLLOW_LINKS)) {
            val dot = displayName.lastIndexOf('.')
            val base = if (dot >= 0) displayName.substring(0, dot) else displayName
            val ext = if (dot >= 0) displayName.substring(dot) else ""
            target = parent.child("$base ($suffix)$ext")
            suffix++
        }
        val created = try {
            if (Document.MIME_TYPE_DIR == mimeType) target.file.mkdir() else target.file.createNewFile()
        } catch (_: IOException) {
            false
        }
        if (!created) throw FileNotFoundException()
        target.id
    }

    override fun renameDocument(documentId: String, displayName: String): String =
        tree.access(documentId) { entry ->
            if (entry.protectedRoot) {
                throw UnsupportedOperationException(context!!.getString(R.string.tc4_documents_error_rename_root))
            }
            val target = entry.sibling(displayName)
            if (Files.exists(target.file.toPath(), NOFOLLOW_LINKS)) {
                throw FileNotFoundException(context!!.getString(R.string.tc4_documents_error_target_exists, displayName))
            }
            if (!entry.file.renameTo(target.file)) {
                throw FileNotFoundException(context!!.getString(R.string.tc4_documents_error_rename_failed, displayName))
            }
            target.id
        }

    override fun deleteDocument(documentId: String) {
        tree.access(documentId) { entry ->
            if (entry.protectedRoot) {
                throw UnsupportedOperationException(context!!.getString(R.string.tc4_documents_error_delete))
            }
            if (!entry.file.delete()) throw FileNotFoundException()
        }
    }

    private fun includeFile(result: MatrixCursor, entry: TinyDocumentTree.Entry) {
        val file = entry.file
        var flags = 0
        if (!entry.virtual && file.canWrite()) {
            flags = flags or if (file.isDirectory) Document.FLAG_DIR_SUPPORTS_CREATE else Document.FLAG_SUPPORTS_WRITE
        }
        if (!entry.protectedRoot && file.parentFile?.canWrite() == true) {
            flags = flags or Document.FLAG_SUPPORTS_DELETE or Document.FLAG_SUPPORTS_RENAME
        }
        val mimeType = getMimeType(file)
        if (mimeType.startsWith("image/")) flags = flags or Document.FLAG_SUPPORTS_THUMBNAIL

        val row = result.newRow()
        row.add(Document.COLUMN_DOCUMENT_ID, entry.id)
        row.add(Document.COLUMN_DISPLAY_NAME, if (entry.virtual)
            context!!.getString(R.string.tc4_documents_root_containers_label) else file.name)
        row.add(Document.COLUMN_SIZE, if (file.isDirectory) null else file.length())
        row.add(Document.COLUMN_MIME_TYPE, mimeType)
        row.add(Document.COLUMN_LAST_MODIFIED, if (entry.virtual) null else file.lastModified())
        row.add(Document.COLUMN_FLAGS, flags)
        row.add(Document.COLUMN_ICON, R.mipmap.ic_launcher)
    }

    private fun getMimeType(file: File): String {
        if (file.isDirectory) return Document.MIME_TYPE_DIR
        val name = file.name
        val dot = name.lastIndexOf('.')
        if (dot >= 0) {
            val mime = MimeTypeMap.getSingleton()
                .getMimeTypeFromExtension(name.substring(dot + 1).lowercase())
            if (mime != null) return mime
        }
        return "application/octet-stream"
    }

    private fun MatrixCursor.addRoot(
        rootId: String, title: String, summary: String, flags: Int,
        docId: String, availableBytes: Long
    ) {
        newRow()
            .add(Root.COLUMN_ROOT_ID, rootId)
            .add(Root.COLUMN_DOCUMENT_ID, docId)
            .add(Root.COLUMN_SUMMARY, summary)
            .add(Root.COLUMN_FLAGS, flags)
            .add(Root.COLUMN_TITLE, title)
            .add(Root.COLUMN_MIME_TYPES, ALL_MIME_TYPES)
            .add(Root.COLUMN_AVAILABLE_BYTES, availableBytes)
            .add(Root.COLUMN_ICON, R.mipmap.ic_launcher)
    }
}
