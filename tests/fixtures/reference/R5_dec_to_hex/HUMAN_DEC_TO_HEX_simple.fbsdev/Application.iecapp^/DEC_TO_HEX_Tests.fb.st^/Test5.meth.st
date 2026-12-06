METHOD Test5
VAR_INPUT
END_VAR

CoUnit.TEST('Test5');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 255;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('FF', sut.HexString, 'Test5 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
