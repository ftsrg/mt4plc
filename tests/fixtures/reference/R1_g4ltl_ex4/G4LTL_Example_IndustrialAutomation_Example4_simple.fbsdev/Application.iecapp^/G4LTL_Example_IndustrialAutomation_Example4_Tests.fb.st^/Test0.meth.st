METHOD Test0
VAR_INPUT
END_VAR

CoUnit.TEST('Test0');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := TRUE;
sut.x1 := FALSE;
sut.x2 := FALSE;
sut.x3 := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.y0, 'Test0 failed for y0');
AssertEquals_BOOL(TRUE, sut.y1, 'Test0 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
