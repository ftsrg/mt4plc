METHOD Test6
VAR_INPUT
END_VAR

CoUnit.TEST('Test6');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 256;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('100', sut.HexString, 'Test6 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
