/*
 * SPDX-License-Identifier: Apache-2.0
 * Blocking USB FunctionFS transport for the Quark recovery kernel.
 */

#pragma once

#include <fcntl.h>
#include <pthread.h>
#include <signal.h>

#include <atomic>

class QuarkUsbSyncConnection final : public BlockingConnection {
  public:
    QuarkUsbSyncConnection(unique_fd control, unique_fd bulk_out, unique_fd bulk_in,
                           std::promise<void> disconnected)
        : control_(std::move(control)),
          bulk_out_(std::move(bulk_out)),
          bulk_in_(std::move(bulk_in)),
          disconnected_(std::move(disconnected)),
          null_(adb_open("/dev/null", O_RDWR | O_CLOEXEC)) {
        CHECK_GE(null_.get(), 0);
    }

    ~QuarkUsbSyncConnection() override {
        bulk_out_.reset();
        bulk_in_.reset();
        control_.reset();
        disconnected_.set_value();
    }

    bool Read(apacket* packet) override {
        if (!Transfer(bulk_out_.get(), &reader_, [&](int fd) {
                return ReadBuffer(fd, &packet->msg, sizeof(packet->msg));
            }) ||
            packet->msg.data_length > MAX_PAYLOAD) {
            return false;
        }
        packet->payload.resize(packet->msg.data_length);
        return Transfer(bulk_out_.get(), &reader_, [&](int fd) {
            return ReadBuffer(fd, packet->payload.data(), packet->payload.size());
        });
    }

    bool Write(apacket* packet) override {
        return Transfer(bulk_in_.get(), &writer_, [&](int fd) {
            return WriteBuffer(fd, &packet->msg, sizeof(packet->msg)) &&
                   WriteBuffer(fd, packet->payload.data(), packet->payload.size());
        });
    }

    bool DoTlsHandshake(RSA*, std::string*) override { return false; }

    void Reset() override { Close(); }

    void Close() override {
        std::lock_guard<std::mutex> guard(lock_);
        if (stopped_.exchange(true)) return;

        // Replace the descriptors before interrupting pending synchronous requests. A thread
        // about to enter read() or write() will then reach /dev/null instead of the USB endpoint.
        for (int fd : {bulk_out_.get(), bulk_in_.get()}) {
            ioctl(fd, FUNCTIONFS_CLEAR_HALT);
            if (TEMP_FAILURE_RETRY(dup3(null_.get(), fd, O_CLOEXEC)) < 0) {
                PLOG(ERROR) << "failed to replace FunctionFS endpoint";
            }
        }
        if (reader_) pthread_kill(*reader_, SIGUSR1);
        if (writer_) pthread_kill(*writer_, SIGUSR1);
    }

    static void InstallInterruptHandler() {
        struct sigaction action = {};
        action.sa_handler = [](int) {};
        sigemptyset(&action.sa_mask);
        CHECK_EQ(sigaction(SIGUSR1, &action, nullptr), 0);
    }

  private:
    template <class Operation>
    bool Transfer(int fd, std::optional<pthread_t>* worker, const Operation& operation) {
        {
            std::lock_guard<std::mutex> guard(lock_);
            if (stopped_.load()) return false;
            *worker = pthread_self();
        }
        const bool transferred = operation(fd);
        std::lock_guard<std::mutex> guard(lock_);
        worker->reset();
        return transferred && !stopped_.load();
    }

    bool ReadBuffer(int fd, void* data, size_t size) {
        auto* bytes = static_cast<char*>(data);
        while (size && !stopped_.load()) {
            // Zero-length USB packets separate transfers and are not EOF.
            const ssize_t count = adb_read(fd, bytes, std::min(size, kUsbReadSize));
            if (count < 0) return false;
            bytes += count;
            size -= count;
        }
        return size == 0;
    }

    bool WriteBuffer(int fd, const void* data, size_t size) {
        auto* bytes = static_cast<const char*>(data);
        while (size && !stopped_.load()) {
            const ssize_t count = adb_write(fd, bytes, std::min(size, kUsbWriteSize));
            if (count <= 0) return false;
            bytes += count;
            size -= count;
        }
        return size == 0;
    }

    unique_fd control_;
    unique_fd bulk_out_;
    unique_fd bulk_in_;
    std::promise<void> disconnected_;
    unique_fd null_;
    std::atomic<bool> stopped_{false};
    std::mutex lock_;
    // These slots are accessed under lock_.
    std::optional<pthread_t> reader_;
    std::optional<pthread_t> writer_;
};
