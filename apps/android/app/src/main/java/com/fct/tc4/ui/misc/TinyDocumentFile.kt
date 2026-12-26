// SPDX-License-Identifier: GPL-3.0-or-later
package com.fct.tc4.ui.misc

import android.content.Context
import android.os.Handler
import android.os.HandlerThread
import android.os.ParcelFileDescriptor
import android.os.ProxyFileDescriptorCallback
import android.os.storage.StorageManager
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.system.StructStat
import java.io.FileDescriptor
import java.io.FileNotFoundException
import java.io.IOException

/** A raw descriptor would keep its original inode after the guest becomes a backup. */
internal class TinyDocumentFile private constructor(
    private val tree: TinyDocumentTree,
    private val id: String,
    private val fd: FileDescriptor
) : ProxyFileDescriptorCallback() {
    companion object {
        private val handler by lazy {
            Handler(HandlerThread("OmarchyDocuments").apply { start() }.looper)
        }

        fun open(context: Context, tree: TinyDocumentTree, id: String, mode: Int): ParcelFileDescriptor {
            val access = mode and ParcelFileDescriptor.MODE_READ_WRITE
            var flags = when (access) {
                ParcelFileDescriptor.MODE_READ_ONLY -> OsConstants.O_RDONLY
                ParcelFileDescriptor.MODE_WRITE_ONLY -> OsConstants.O_WRONLY
                ParcelFileDescriptor.MODE_READ_WRITE -> OsConstants.O_RDWR
                else -> throw FileNotFoundException()
            } or OsConstants.O_NOFOLLOW or OsConstants.O_CLOEXEC or OsConstants.O_NONBLOCK
            if (mode and ParcelFileDescriptor.MODE_APPEND != 0) flags = flags or OsConstants.O_APPEND
            return try {
                tree.access(id) { entry ->
                    if (!entry.file.isFile) throw FileNotFoundException()
                    val file = Os.open(entry.file.path, flags, 0)
                    var proxied = false
                    try {
                        verify(entry, file)
                        val result = if (entry.omarchy) {
                            val storage = context.getSystemService(StorageManager::class.java)
                                ?: throw FileNotFoundException()
                            storage.openProxyFileDescriptor(access, TinyDocumentFile(tree, id, file), handler)
                                .also { proxied = true }
                        } else ParcelFileDescriptor.dup(file)
                        // A failed proxy setup must not erase the user's existing file.
                        try {
                            if (mode and ParcelFileDescriptor.MODE_TRUNCATE != 0) Os.ftruncate(file, 0)
                            result
                        } catch (error: ErrnoException) {
                            result.close()
                            throw error
                        }
                    } finally {
                        if (!proxied) Os.close(file) // otherwise onRelease owns it
                    }
                }
            } catch (_: ErrnoException) {
                throw FileNotFoundException()
            } catch (_: IOException) {
                throw FileNotFoundException()
            }
        }

        private fun StructStat.identity() = TinyDocumentTree.FileIdentity(st_dev, st_ino, st_nlink)

        private fun verify(entry: TinyDocumentTree.Entry, fd: FileDescriptor) {
            val handle = Os.fstat(fd)
            if (!OsConstants.S_ISREG(handle.st_mode)) throw FileNotFoundException()
            handle.identity().requireCurrent(Os.lstat(entry.file.path).identity())
        }
    }

    private fun <T> checked(operation: () -> T): T = try {
        tree.access(id) { current ->
            verify(current, fd)
            operation()
        }
    } catch (_: FileNotFoundException) {
        throw ErrnoException("document", OsConstants.EACCES)
    } catch (_: IOException) {
        throw ErrnoException("document", OsConstants.EIO)
    }

    override fun onGetSize(): Long = checked { Os.fstat(fd).st_size }
    override fun onRead(offset: Long, size: Int, data: ByteArray) = checked { Os.pread(fd, data, 0, size, offset) }
    override fun onWrite(offset: Long, size: Int, data: ByteArray) = checked { Os.pwrite(fd, data, 0, size, offset) }
    override fun onFsync() = checked { Os.fsync(fd) }
    override fun onRelease() { Os.close(fd) }
}
