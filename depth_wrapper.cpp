/**
 * Robust OrbbecSDK RGB+Depth frame reader with frame synchronization
 *
 * Frame Format:
 *   [FRAME_MARKER:4][STREAM_TYPE:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][FRAME_MARKER:4]
 *   All integers are little-endian uint32
 *   STREAM_TYPE: 0 = DEPTH (uint16), 1 = RGB (uint8 x 3 channels)
 *
 * This format ensures the Python reader can resynchronize if corruption occurs.
 */

#include "libobsensor/hpp/Pipeline.hpp"
#include "libobsensor/hpp/Frame.hpp"
#include "libobsensor/h/Context.h"
#include <iostream>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <zlib.h>

// Frame synchronization markers
const uint32_t FRAME_MARKER = 0xDEADBEEF;

// Stream type identifiers
const uint32_t STREAM_TYPE_DEPTH = 0;
const uint32_t STREAM_TYPE_RGB = 1;

// Calculate CRC32 of data
uint32_t calculate_crc32(const uint8_t* data, uint32_t length) {
    return crc32(0L, data, length);
}

// Write frame with robust header and CRC32 checksum
void write_frame(uint32_t stream_type, uint32_t width, uint32_t height, const uint8_t* data, uint32_t data_size) {
    // Calculate CRC32 of the frame data
    uint32_t crc32_value = calculate_crc32(data, data_size);

    // Flush stderr before writing binary data to stdout
    fflush(stderr);

    // Write frame marker (synchronization point)
    fwrite(&FRAME_MARKER, 4, 1, stdout);

    // Write stream type (DEPTH=0, RGB=1)
    fwrite(&stream_type, 4, 1, stdout);

    // Write width, height, size (all little-endian uint32)
    fwrite(&width, 4, 1, stdout);
    fwrite(&height, 4, 1, stdout);
    fwrite(&data_size, 4, 1, stdout);

    // Write CRC32
    fwrite(&crc32_value, 4, 1, stdout);

    // Write frame data in chunks
    const uint32_t CHUNK_SIZE = 65536;  // 64KB chunks
    for (uint32_t offset = 0; offset < data_size; offset += CHUNK_SIZE) {
        uint32_t to_write = (offset + CHUNK_SIZE > data_size) ? (data_size - offset) : CHUNK_SIZE;
        fwrite(data + offset, to_write, 1, stdout);
    }

    // Write end marker
    fwrite(&FRAME_MARKER, 4, 1, stdout);

    // Flush stdout to ensure frame is sent immediately
    fflush(stdout);
}

int main() {
    try {
        // Disable OrbbecSDK internal logging before creating pipeline
        // This prevents the SDK from writing debug logs to stdout/stderr
        ob_error *error = nullptr;
        ob_set_logger_severity(OB_LOG_SEVERITY_OFF, &error);

        // Set stdout to completely unbuffered (critical for binary frame data)
        setvbuf(stdout, NULL, _IONBF, 0);
        setvbuf(stderr, NULL, _IONBF, 0);

        // Debug: Log startup (all to stderr only)
        fprintf(stderr, "[wrapper] Starting OrbbecSDK depth+color camera wrapper...\n");
        fprintf(stderr, "[wrapper] Frame format: [MARKER:4][STREAM_TYPE:4][W:4][H:4][SIZE:4][CRC32:4][DATA:SIZE][MARKER:4]\n");
        fprintf(stderr, "[wrapper] STREAM_TYPE: 0=DEPTH (uint16), 1=COLOR (uint8x3)\n");
        fflush(stderr);

        // Create pipeline with default device
        fprintf(stderr, "[wrapper] Creating pipeline...\n");
        fflush(stderr);
        ob::Pipeline pipe;
        fprintf(stderr, "[wrapper] Pipeline created\n");
        fflush(stderr);

        // Configure depth stream only
        // Astra Pro does NOT support simultaneous depth+color on Jetson (hardware limitation)
        fprintf(stderr, "[wrapper] Configuring depth stream (color disabled - hardware limitation)...\n");
        fflush(stderr);
        auto config = std::make_shared<ob::Config>();
        config->enableVideoStream(OB_STREAM_DEPTH);
        fprintf(stderr, "[wrapper] Depth stream enabled\n");
        fflush(stderr);

        // Start pipeline
        fprintf(stderr, "[wrapper] Starting pipeline...\n");
        fflush(stderr);
        pipe.start(config);
        fprintf(stderr, "[wrapper] Pipeline started\n");
        fflush(stderr);

        // Skip profile verification - just start streaming
        // (The profile will be determined from the first depth frame)

        fprintf(stderr, "[wrapper] Entering frame loop\n");
        fflush(stderr);

        // Main capture loop
        int frame_count = 0;
        int consecutive_timeouts = 0;
        const int MAX_CONSECUTIVE_TIMEOUTS = 600;  // Allow up to 600 consecutive 500ms timeouts (~5 minutes)

        while(true) {
            try {
                // Wait for synchronized frame set (timeout 500ms for reliable frame capture)
                auto frameset = pipe.waitForFrames(500);
                if(!frameset) {
                    consecutive_timeouts++;
                    if(consecutive_timeouts == 1) {
                        fprintf(stderr, "[wrapper] First timeout at frame %d\n", frame_count);
                        fflush(stderr);
                    }
                    if(consecutive_timeouts > MAX_CONSECUTIVE_TIMEOUTS) {
                        fprintf(stderr, "[wrapper] ERROR: Exceeded max consecutive timeouts (%d), stopping\n",
                                consecutive_timeouts);
                        fflush(stderr);
                        break;
                    }
                    // Keep trying even with timeouts
                    continue;
                }

                consecutive_timeouts = 0;  // Reset timeout counter on successful frame

                // Get depth frame (always present)
                auto depthFrame = frameset->depthFrame();
                if(!depthFrame) {
                    fprintf(stderr, "[wrapper] Warning: frameset has no depth frame at frame %d\n", frame_count);
                    fflush(stderr);
                    continue;
                }

                // Extract depth frame data
                uint32_t depth_width = depthFrame->width();
                uint32_t depth_height = depthFrame->height();
                uint8_t* depth_data = (uint8_t*)depthFrame->data();
                uint32_t depth_size = depth_width * depth_height * 2;  // 16-bit depth

                // Only log every 10 frames to reduce noise
                if(frame_count % 10 == 0 || frame_count < 5) {
                    fprintf(stderr, "[wrapper] Frame %d: Depth %ux%u (%u bytes)\n",
                            frame_count, depth_width, depth_height, depth_size);
                    fflush(stderr);
                }

                // Write depth frame to stdout
                write_frame(STREAM_TYPE_DEPTH, depth_width, depth_height, depth_data, depth_size);

                // Note: Color frame skipped - not available in depth-only mode

                frame_count++;

            } catch(const std::exception& loop_e) {
                fprintf(stderr, "[wrapper] ERROR in main loop at frame %d: %s\n", frame_count, loop_e.what());
                fflush(stderr);
                // Continue trying to recover
                continue;
            } catch(...) {
                fprintf(stderr, "[wrapper] UNKNOWN ERROR in main loop at frame %d\n", frame_count);
                fflush(stderr);
                continue;
            }
        }

        fprintf(stderr, "[wrapper] Main loop exited after %d frames\n", frame_count);
        fflush(stderr);

        pipe.stop();
        return 0;

    } catch(const std::exception& e) {
        fprintf(stderr, "ERROR: %s\n", e.what());
        fflush(stderr);
        return 1;
    }
}
