/**
 * Minimal OrbbecSDK depth frame reader
 * Outputs: width (4 bytes) + height (4 bytes) + raw depth data (uint16 * w * h)
 * Reads from Astra Pro and streams to stdout
 */

#include "libobsensor/hpp/Pipeline.hpp"
#include "libobsensor/hpp/Frame.hpp"
#include <iostream>
#include <cstring>

int main() {
    try {
        // Debug: Log startup
        std::cerr << "[wrapper] Starting depth wrapper..." << std::endl;
        std::cerr.flush();

        // Create pipeline with default device
        std::cerr << "[wrapper] Creating pipeline..." << std::endl;
        std::cerr.flush();
        ob::Pipeline pipe;
        std::cerr << "[wrapper] Pipeline created" << std::endl;
        std::cerr.flush();

        // Configure depth stream with 640x480 resolution
        std::cerr << "[wrapper] Configuring depth stream..." << std::endl;
        std::cerr.flush();
        auto config = std::make_shared<ob::Config>();

        try {
            // Try to create a 640x480 depth profile
            auto depth_profile = std::make_shared<ob::StreamProfile>();
            auto video_profile = depth_profile->as<ob::VideoStreamProfile>();

            // Create config and explicitly set resolution
            config->enableVideoStream(OB_STREAM_DEPTH, 640, 480, OB_FPS_30);
            std::cerr << "[wrapper] Requested 640x480 @ 30fps" << std::endl;
        } catch(...) {
            std::cerr << "[wrapper] Could not set 640x480, using default" << std::endl;
            config->enableVideoStream(OB_STREAM_DEPTH);
        }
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
                std::cerr << "[wrapper] No frameset" << std::endl;
                continue;
            }

            std::cerr << "[wrapper] Got frameset" << std::endl;
            std::cerr.flush();

            // Get depth frame
            auto depthFrame = frameset->depthFrame();
            if(!depthFrame) {
                std::cerr << "[wrapper] No depth frame in frameset" << std::endl;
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

            // Output format: [width:4][height:4][data:w*h*2]
            std::cout.write((const char*)&width, 4);
            std::cout.write((const char*)&height, 4);
            std::cout.write((const char*)data, data_size);
            std::cout.flush();

            frame_count++;
        }

        pipe.stop();
        return 0;

    } catch(const std::exception& e) {
        std::cerr << "ERROR: " << e.what() << std::endl;
        return 1;
    }
}
