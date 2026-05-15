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
        // Create pipeline with default device
        ob::Pipeline pipe;

        // Configure depth stream
        auto config = std::make_shared<ob::Config>();
        config->enableVideoStream(OB_STREAM_DEPTH);

        // Start pipeline
        pipe.start(config);

        // Main capture loop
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

            // Output format: [width:4][height:4][data:w*h*2]
            std::cout.write((const char*)&width, 4);
            std::cout.write((const char*)&height, 4);
            std::cout.write((const char*)data, data_size);
            std::cout.flush();
        }

        pipe.stop();
        return 0;

    } catch(const std::exception& e) {
        std::cerr << "ERROR: " << e.what() << std::endl;
        return 1;
    }
}
