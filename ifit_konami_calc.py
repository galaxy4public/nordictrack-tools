#!/usr/bin/env python3
import sys

class JavaRandom:
    """
    A Python implementation of Java's java.util.Random Linear Congruential Generator (LCG).
    This is required because Python's native random module uses the Mersenne Twister, 
    which will not generate the same numbers as the Android/Java environment.
    """
    def __init__(self, seed):
        # Java initializes the seed as: (seed ^ 0x5DEECE66DL) & ((1L << 48) - 1)
        self.seed = (seed ^ 0x5DEECE66D) & ((1 << 48) - 1)

    def next(self, bits):
        # Java's next(bits) logic: seed = (seed * 0x5DEECE66DL + 0xBL) & ((1L << 48) - 1)
        self.seed = (self.seed * 0x5DEECE66D + 0xB) & ((1 << 48) - 1)
        return self.seed >> (48 - bits)

    def next_int(self, bound):
        if bound <= 0:
            raise ValueError("Bound must be positive")
            
        r = self.next(31)
        m = bound - 1
        
        # If bound is a power of 2
        if (bound & m) == 0:
            r = (bound * r) >> 31
        else:
            u = r
            r = u % bound
            while u - r + m < 0:
                u = self.next(31)
                r = u % bound
        return r

def main():
    print("========================================")
    print("  iFit Privileged Mode PIN Generator  ")
    print("========================================")
    
    if len(sys.argv) == 2:
        try:
            challenge_code = int(sys.argv[1])
        except ValueError:
            print("[-] Error: Challenge code must be a number.")
            sys.exit(1)
    else:
        try:
            challenge_input = input("Enter the Challenge Code displayed on the tablet: ").strip()
            challenge_code = int(challenge_input)
        except ValueError:
            print("[-] Error: Challenge code must be a number.")
            sys.exit(1)

    # iFit Logic: new Random((long) Integer.parseInt(code)).nextInt(999999)
    rnd = JavaRandom(challenge_code)
    response_pin = rnd.next_int(999999)
    
    print("\n[+] Calculation Complete!")
    print(f"    Challenge Code : {challenge_code}")
    # The Eru verification uses Integer.parseInt(attempt), so leading zeros are safely parsed
    print(f"    Unlock PIN     : {response_pin:06d}")
    print("========================================\n")

if __name__ == "__main__":
    main()
