METHOD Test8
VAR_INPUT
END_VAR

CoUnit.TEST('Test8');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 4096;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('1000', sut.HexString, 'Test8 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
