import time
import argparse
import multiprocessing
import os
import signal
import sys

def cpu_stress(target_load):
    """
    Consume CPU cycles to approximate a target load.
    target_load: 0.0 to 1.0 (not fully precise, but generates load)
    """
    while True:
        start_time = time.time()
        # Busy loop for a portion of the time
        while time.time() - start_time < target_load:
            pass
        # Sleep for the rest
        time.sleep(1.0 - target_load)

def memory_stress(target_mb):
    """
    Allocate memory to consume RAM.
    """
    try:
        # Allocate roughly target_mb Megabytes
        # Each integer is 28 bytes + value, but let's approximate with bytearray
        data = bytearray(target_mb * 1024 * 1024)
        # Touch the memory to ensure it's actually allocated (prevent COW optimization)
        for i in range(0, len(data), 4096):
            data[i] = 1
        while True:
            time.sleep(1)
            # Keep touching to prevent swap out?
            data[0] = 1
    except MemoryError:
        print(f"Error: Could not allocate {target_mb}MB")
        sys.exit(1)

def handle_signal(signum, frame):
    print("Stopping stress test...")
    sys.exit(0)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stress CPU and Memory")
    parser.add_argument("--cpu-cores", type=int, default=1, help="Number of CPU cores to stress")
    parser.add_argument("--cpu-load", type=float, default=1.0, help="CPU load per core (0.0-1.0)")
    parser.add_argument("--memory-mb", type=int, default=0, help="Memory to allocate in MB")
    
    args = parser.parse_args()
    
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    
    processes = []
    
    print(f"Starting stress test: {args.cpu_cores} CPUs @ {args.cpu_load*100}%, {args.memory_mb}MB RAM")
    
    # Start CPU stressors
    for _ in range(args.cpu_cores):
        p = multiprocessing.Process(target=cpu_stress, args=(args.cpu_load,))
        p.daemon = True
        p.start()
        processes.append(p)
        
    # Start Memory stressor
    if args.memory_mb > 0:
        p = multiprocessing.Process(target=memory_stress, args=(args.memory_mb,))
        p.daemon = True
        p.start()
        processes.append(p)
        
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            p.terminate()
