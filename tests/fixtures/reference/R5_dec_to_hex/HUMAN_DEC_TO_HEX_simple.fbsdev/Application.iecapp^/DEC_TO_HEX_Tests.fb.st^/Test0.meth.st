METHOD Test0
VAR_INPUT
END_VAR

CoUnit.TEST('Test0');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 0;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('0', sut.HexString, 'Test0 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
