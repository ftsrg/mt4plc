METHOD Test7
VAR_INPUT
END_VAR

CoUnit.TEST('Test7');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := TRUE;
sut.x1 := TRUE;
sut.x2 := TRUE;
sut.x3 := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.y0, 'Test7 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test7 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
