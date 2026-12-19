# A four-sample pressure record

## Methods

(A) The filter gain is 2.5.

(B) The difference branch subtracts the current sample from the previous one.

(C) In the difference branch the output is given by $y_i=2.5(x_i-x_{i-1})$.

(D) The filter uses the final input as the previous sample at the first step.

(E) The recorded run enabled the smoothing branch.

(F) The time between samples was 0.001 milliseconds.

(G) The smoothing branch implements $y_i=2.5(x_i+x_{i-1})$.

(H) The gain is exactly 2.05.

(I) The filter subtracts the sample mean before calculating differences.

## Results

(J) The recorded peak was 7.5 pascals.

(K) The test asserts the complete four-element output of the difference branch.

(L) The recorded first output was 2.5 pascals.
