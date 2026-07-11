/**
 * Robust OrbbecSDK depth frame reader with frame synchronization
 *
 * Frame Format:
 *   [FRAME_MARKER:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][FRAME_MARKER:4]
 *   All integers are little-endian uint32
 *
 * This format ensures the Python reader can resynchronize if corruption occurs.
 */

#include "libobsensor/hpp/Pipeline.hpp"
#include "libobsensor/h/Context.h"
#include "libobsensor/hpp/Frame.hpp"
#include <iostream>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <zlib.h>

// Frame synchronization markers
const uint32_t FRAME_MARKER = 0xDEADBEEF;

// Calculate CRC32 of data
uint32_t calculate_crc32(const uint8_t* data, uint32_t length) {
    return crc32(0L, data, length);
}

// Write frame with robust header and CRC32 checksum
void write_frame(uint32_t width, uint32_t height, const uint16_t* data) {
    uint32_t data_size = width * height * 2;
    const uint8_t* data_bytes = (const uint8_t*)data;

    // Stream type: 0 = DEPTH
    uint32_t stream_type = 0;
    uint32_t crc32_value = calculate_crc32(data_bytes, data_size);

    // Flush stderr before writing binary data to stdout
    fflush(stderr);

    // Write frame marker (synchronization point)
    fwrite(&FRAME_MARKER, 4, 1, stdout);
    fwrite(&stream_type, 4, 1, stdout);

    // Write width, height, size (all little-endian uint32)
    fwrite(&width, 4, 1, stdout);
    fwrite(&height, 4, 1, stdout);
    fwrite(&data_size, 4, 1, stdout);

    // Write CRC32
    fwrite(&crc32_value, 4, 1, stdout);

    // Write depth data in chunks
    const uint32_t CHUNK_SIZE = 65536;  // 64KB chunks
    for (uint32_t offset = 0; offset < data_size; offset += CHUNK_SIZE) {
        uint32_t to_write = (offset + CHUNK_SIZE > data_size) ? (data_size - offset) : CHUNK_SIZE;
        fwrite(data_bytes + offset, to_write, 1, stdout);
    }

    // Write end marker
    fwrite(&FRAME_MARKER, 4, 1, stdout);

    // Flush stdout to ensure frame is sent immediately (unbuffered, but flush anyway)
    fflush(stdout);
}

int main() {
    try {
        // Disable OrbbecSDK internal logging before creating pipeline
        // This prevents the SDK from writing debug logs to stdout/stderr
        ob_set_logger_severity(OB_LOG_SEVERITY_OFF, nullptr);

        // Set stdout to completely unbuffered (critical for binary frame data)
        setvbuf(stdout, NULL, _IONBF, 0);
        setvbuf(stderr, NULL, _IONBF, 0);

        // Debug: Log startup (all to stderr only)
        fprintf(stderr, "[wrapper] Starting robust depth wrapper...\n");
        fprintf(stderr, "[wrapper] Frame format: [MARKER:4][W:4][H:4][SIZE:4][CRC32:4][DATA:SIZE][MARKER:4]\n");
        fflush(stderr);

        // Create pipeline with default device
        fprintf(stderr, "[wrapper] Creating pipeline...\n");
        fflush(stderr);
        ob::Pipeline pipe;
        fprintf(stderr, "[wrapper] Pipeline created\n");
        fflush(stderr);

        // Configure depth stream
        fprintf(stderr, "[wrapper] Configuring depth stream...\n");
        fflush(stderr);
        auto config = std::make_shared<ob::Config>();
        config->enableVideoStream(OB_STREAM_DEPTH);
        fprintf(stderr, "[wrapper] Depth stream enabled\n");
        fflush(stderr);

        // Start pipeline
        fprintf(stderr, "[wrapper] Starting pipeline...\n");
        fflush(stderr);
        pipe.start(config);
        fprintf(stderr, "[wrapper] Pipeline started, entering frame loop\n");
        fflush(stderr);

        // Main capture loop
        int frame_count = 0;
        while(true) {
            // Wait for frames (100ms timeout)
            auto frameset = pipe.waitForFrames(100);
            if(!frameset) {
                continue;
            }

            // Get depth frame
            auto depthFrame = frameset->depthFrame();
            if(!depthFrame) {
                continue;
            }

            // Extract frame data
            uint32_t width = depthFrame->width();
            uint32_t height = depthFrame->height();
            uint16_t* data = (uint16_t*)depthFrame->data();
            uint32_t data_size = width * height * 2;

            fprintf(stderr, "[wrapper] Frame %d: %ux%u (%u bytes)\n", frame_count, width, height, data_size);
            fflush(stderr);

            // Write frame with robust format (STDOUT ONLY - binary data)
            // write_frame() handles all flushing internally
            write_frame(width, height, data);

            frame_count++;
        }

        pipe.stop();
        return 0;

    } catch(const ob::Error& e) {
        fprintf(stderr, "OrbbecSDK ERROR: %s\n", e.getMessage());
        fflush(stderr);
        return 1;
    } catch(const std::exception& e) {
        fprintf(stderr, "ERROR: %s\n", e.what());
        fflush(stderr);
        return 1;
    } catch(...) {
        fprintf(stderr, "UNKNOWN ERROR: Unhandled exception\n");
        fflush(stderr);
        return 1;
    }
}
