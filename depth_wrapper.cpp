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
#include "libobsensor/hpp/Frame.hpp"
#include <iostream>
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

    // Calculate CRC32 of the depth data
    uint32_t crc32_value = calculate_crc32(data_bytes, data_size);

    // Write frame marker (synchronization point)
    std::cout.write((const char*)&FRAME_MARKER, 4);

    // Write width, height, size (all little-endian uint32)
    std::cout.write((const char*)&width, 4);
    std::cout.write((const char*)&height, 4);
    std::cout.write((const char*)&data_size, 4);

    // Write CRC32
    std::cout.write((const char*)&crc32_value, 4);

    // Write depth data in chunks
    const uint32_t CHUNK_SIZE = 65536;  // 64KB chunks
    for (uint32_t offset = 0; offset < data_size; offset += CHUNK_SIZE) {
        uint32_t to_write = (offset + CHUNK_SIZE > data_size) ? (data_size - offset) : CHUNK_SIZE;
        std::cout.write((const char*)(data_bytes + offset), to_write);
    }

    // Write end marker
    std::cout.write((const char*)&FRAME_MARKER, 4);

    // Flush to ensure frame is sent immediately
    std::cout.flush();
}

int main() {
    try {
        // Debug: Log startup
        std::cerr << "[wrapper] Starting robust depth wrapper..." << std::endl;
        std::cerr << "[wrapper] Frame format: [MARKER:4][W:4][H:4][SIZE:4][CRC32:4][DATA:SIZE][MARKER:4]" << std::endl;
        std::cerr.flush();

        // Create pipeline with default device
        std::cerr << "[wrapper] Creating pipeline..." << std::endl;
        std::cerr.flush();
        ob::Pipeline pipe;
        std::cerr << "[wrapper] Pipeline created" << std::endl;
        std::cerr.flush();

        // Configure depth stream
        std::cerr << "[wrapper] Configuring depth stream..." << std::endl;
        std::cerr.flush();
        auto config = std::make_shared<ob::Config>();
        config->enableVideoStream(OB_STREAM_DEPTH);
        std::cerr << "[wrapper] Depth stream enabled" << std::endl;
        std::cerr.flush();

        // Start pipeline
        std::cerr << "[wrapper] Starting pipeline..." << std::endl;
        std::cerr.flush();
        pipe.start(config);
        std::cerr << "[wrapper] Pipeline started, entering frame loop" << std::endl;
        std::cerr.flush();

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

            std::cerr << "[wrapper] Frame " << frame_count << ": " << width << "x" << height
                      << " (" << data_size << " bytes)" << std::endl;
            std::cerr.flush();

            // Write frame with robust format
            write_frame(width, height, data);

            frame_count++;
        }

        pipe.stop();
        return 0;

    } catch(const std::exception& e) {
        std::cerr << "ERROR: " << e.what() << std::endl;
        return 1;
    }
}
