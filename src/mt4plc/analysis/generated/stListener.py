# Generated from st.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .stParser import stParser
else:
    from stParser import stParser

# This class defines a complete listener for a parse tree produced by stParser.
class stListener(ParseTreeListener):

    # Enter a parse tree produced by stParser#r.
    def enterR(self, ctx:stParser.RContext):
        pass

    # Exit a parse tree produced by stParser#r.
    def exitR(self, ctx:stParser.RContext):
        pass


    # Enter a parse tree produced by stParser#whileStatement.
    def enterWhileStatement(self, ctx:stParser.WhileStatementContext):
        pass

    # Exit a parse tree produced by stParser#whileStatement.
    def exitWhileStatement(self, ctx:stParser.WhileStatementContext):
        pass


    # Enter a parse tree produced by stParser#forStatement.
    def enterForStatement(self, ctx:stParser.ForStatementContext):
        pass

    # Exit a parse tree produced by stParser#forStatement.
    def exitForStatement(self, ctx:stParser.ForStatementContext):
        pass


    # Enter a parse tree produced by stParser#ifStatement.
    def enterIfStatement(self, ctx:stParser.IfStatementContext):
        pass

    # Exit a parse tree produced by stParser#ifStatement.
    def exitIfStatement(self, ctx:stParser.IfStatementContext):
        pass


    # Enter a parse tree produced by stParser#whileCondition.
    def enterWhileCondition(self, ctx:stParser.WhileConditionContext):
        pass

    # Exit a parse tree produced by stParser#whileCondition.
    def exitWhileCondition(self, ctx:stParser.WhileConditionContext):
        pass


    # Enter a parse tree produced by stParser#whileBlockStatements.
    def enterWhileBlockStatements(self, ctx:stParser.WhileBlockStatementsContext):
        pass

    # Exit a parse tree produced by stParser#whileBlockStatements.
    def exitWhileBlockStatements(self, ctx:stParser.WhileBlockStatementsContext):
        pass


    # Enter a parse tree produced by stParser#repeatStatement.
    def enterRepeatStatement(self, ctx:stParser.RepeatStatementContext):
        pass

    # Exit a parse tree produced by stParser#repeatStatement.
    def exitRepeatStatement(self, ctx:stParser.RepeatStatementContext):
        pass


    # Enter a parse tree produced by stParser#switchStatement.
    def enterSwitchStatement(self, ctx:stParser.SwitchStatementContext):
        pass

    # Exit a parse tree produced by stParser#switchStatement.
    def exitSwitchStatement(self, ctx:stParser.SwitchStatementContext):
        pass


    # Enter a parse tree produced by stParser#block.
    def enterBlock(self, ctx:stParser.BlockContext):
        pass

    # Exit a parse tree produced by stParser#block.
    def exitBlock(self, ctx:stParser.BlockContext):
        pass


    # Enter a parse tree produced by stParser#dataBlock.
    def enterDataBlock(self, ctx:stParser.DataBlockContext):
        pass

    # Exit a parse tree produced by stParser#dataBlock.
    def exitDataBlock(self, ctx:stParser.DataBlockContext):
        pass


    # Enter a parse tree produced by stParser#typeBlock.
    def enterTypeBlock(self, ctx:stParser.TypeBlockContext):
        pass

    # Exit a parse tree produced by stParser#typeBlock.
    def exitTypeBlock(self, ctx:stParser.TypeBlockContext):
        pass


    # Enter a parse tree produced by stParser#fbBlock.
    def enterFbBlock(self, ctx:stParser.FbBlockContext):
        pass

    # Exit a parse tree produced by stParser#fbBlock.
    def exitFbBlock(self, ctx:stParser.FbBlockContext):
        pass


    # Enter a parse tree produced by stParser#fcBlock.
    def enterFcBlock(self, ctx:stParser.FcBlockContext):
        pass

    # Exit a parse tree produced by stParser#fcBlock.
    def exitFcBlock(self, ctx:stParser.FcBlockContext):
        pass


    # Enter a parse tree produced by stParser#prgBlock.
    def enterPrgBlock(self, ctx:stParser.PrgBlockContext):
        pass

    # Exit a parse tree produced by stParser#prgBlock.
    def exitPrgBlock(self, ctx:stParser.PrgBlockContext):
        pass


    # Enter a parse tree produced by stParser#methodBlock.
    def enterMethodBlock(self, ctx:stParser.MethodBlockContext):
        pass

    # Exit a parse tree produced by stParser#methodBlock.
    def exitMethodBlock(self, ctx:stParser.MethodBlockContext):
        pass


    # Enter a parse tree produced by stParser#blockName.
    def enterBlockName(self, ctx:stParser.BlockNameContext):
        pass

    # Exit a parse tree produced by stParser#blockName.
    def exitBlockName(self, ctx:stParser.BlockNameContext):
        pass


    # Enter a parse tree produced by stParser#dbInstanceName.
    def enterDbInstanceName(self, ctx:stParser.DbInstanceNameContext):
        pass

    # Exit a parse tree produced by stParser#dbInstanceName.
    def exitDbInstanceName(self, ctx:stParser.DbInstanceNameContext):
        pass


    # Enter a parse tree produced by stParser#structType.
    def enterStructType(self, ctx:stParser.StructTypeContext):
        pass

    # Exit a parse tree produced by stParser#structType.
    def exitStructType(self, ctx:stParser.StructTypeContext):
        pass


    # Enter a parse tree produced by stParser#variableDefinitions.
    def enterVariableDefinitions(self, ctx:stParser.VariableDefinitionsContext):
        pass

    # Exit a parse tree produced by stParser#variableDefinitions.
    def exitVariableDefinitions(self, ctx:stParser.VariableDefinitionsContext):
        pass


    # Enter a parse tree produced by stParser#variableDefinition.
    def enterVariableDefinition(self, ctx:stParser.VariableDefinitionContext):
        pass

    # Exit a parse tree produced by stParser#variableDefinition.
    def exitVariableDefinition(self, ctx:stParser.VariableDefinitionContext):
        pass


    # Enter a parse tree produced by stParser#weirdThing.
    def enterWeirdThing(self, ctx:stParser.WeirdThingContext):
        pass

    # Exit a parse tree produced by stParser#weirdThing.
    def exitWeirdThing(self, ctx:stParser.WeirdThingContext):
        pass


    # Enter a parse tree produced by stParser#variableType.
    def enterVariableType(self, ctx:stParser.VariableTypeContext):
        pass

    # Exit a parse tree produced by stParser#variableType.
    def exitVariableType(self, ctx:stParser.VariableTypeContext):
        pass


    # Enter a parse tree produced by stParser#udtType.
    def enterUdtType(self, ctx:stParser.UdtTypeContext):
        pass

    # Exit a parse tree produced by stParser#udtType.
    def exitUdtType(self, ctx:stParser.UdtTypeContext):
        pass


    # Enter a parse tree produced by stParser#elementaryType.
    def enterElementaryType(self, ctx:stParser.ElementaryTypeContext):
        pass

    # Exit a parse tree produced by stParser#elementaryType.
    def exitElementaryType(self, ctx:stParser.ElementaryTypeContext):
        pass


    # Enter a parse tree produced by stParser#arrayType.
    def enterArrayType(self, ctx:stParser.ArrayTypeContext):
        pass

    # Exit a parse tree produced by stParser#arrayType.
    def exitArrayType(self, ctx:stParser.ArrayTypeContext):
        pass


    # Enter a parse tree produced by stParser#arrayRange.
    def enterArrayRange(self, ctx:stParser.ArrayRangeContext):
        pass

    # Exit a parse tree produced by stParser#arrayRange.
    def exitArrayRange(self, ctx:stParser.ArrayRangeContext):
        pass


    # Enter a parse tree produced by stParser#dbAssignments.
    def enterDbAssignments(self, ctx:stParser.DbAssignmentsContext):
        pass

    # Exit a parse tree produced by stParser#dbAssignments.
    def exitDbAssignments(self, ctx:stParser.DbAssignmentsContext):
        pass


    # Enter a parse tree produced by stParser#dbAssignment.
    def enterDbAssignment(self, ctx:stParser.DbAssignmentContext):
        pass

    # Exit a parse tree produced by stParser#dbAssignment.
    def exitDbAssignment(self, ctx:stParser.DbAssignmentContext):
        pass


    # Enter a parse tree produced by stParser#nonRetainBlock.
    def enterNonRetainBlock(self, ctx:stParser.NonRetainBlockContext):
        pass

    # Exit a parse tree produced by stParser#nonRetainBlock.
    def exitNonRetainBlock(self, ctx:stParser.NonRetainBlockContext):
        pass


    # Enter a parse tree produced by stParser#blockVarDeclarations.
    def enterBlockVarDeclarations(self, ctx:stParser.BlockVarDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockVarDeclarations.
    def exitBlockVarDeclarations(self, ctx:stParser.BlockVarDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockTempVars.
    def enterBlockTempVars(self, ctx:stParser.BlockTempVarsContext):
        pass

    # Exit a parse tree produced by stParser#blockTempVars.
    def exitBlockTempVars(self, ctx:stParser.BlockTempVarsContext):
        pass


    # Enter a parse tree produced by stParser#blockInOutDeclarations.
    def enterBlockInOutDeclarations(self, ctx:stParser.BlockInOutDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockInOutDeclarations.
    def exitBlockInOutDeclarations(self, ctx:stParser.BlockInOutDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockInputDeclarations.
    def enterBlockInputDeclarations(self, ctx:stParser.BlockInputDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockInputDeclarations.
    def exitBlockInputDeclarations(self, ctx:stParser.BlockInputDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockOutputDeclarations.
    def enterBlockOutputDeclarations(self, ctx:stParser.BlockOutputDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockOutputDeclarations.
    def exitBlockOutputDeclarations(self, ctx:stParser.BlockOutputDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockConstDeclarations.
    def enterBlockConstDeclarations(self, ctx:stParser.BlockConstDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockConstDeclarations.
    def exitBlockConstDeclarations(self, ctx:stParser.BlockConstDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockStaticDeclarations.
    def enterBlockStaticDeclarations(self, ctx:stParser.BlockStaticDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockStaticDeclarations.
    def exitBlockStaticDeclarations(self, ctx:stParser.BlockStaticDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockLabelDeclarations.
    def enterBlockLabelDeclarations(self, ctx:stParser.BlockLabelDeclarationsContext):
        pass

    # Exit a parse tree produced by stParser#blockLabelDeclarations.
    def exitBlockLabelDeclarations(self, ctx:stParser.BlockLabelDeclarationsContext):
        pass


    # Enter a parse tree produced by stParser#blockFunctionality.
    def enterBlockFunctionality(self, ctx:stParser.BlockFunctionalityContext):
        pass

    # Exit a parse tree produced by stParser#blockFunctionality.
    def exitBlockFunctionality(self, ctx:stParser.BlockFunctionalityContext):
        pass


    # Enter a parse tree produced by stParser#function_type.
    def enterFunction_type(self, ctx:stParser.Function_typeContext):
        pass

    # Exit a parse tree produced by stParser#function_type.
    def exitFunction_type(self, ctx:stParser.Function_typeContext):
        pass


    # Enter a parse tree produced by stParser#stat.
    def enterStat(self, ctx:stParser.StatContext):
        pass

    # Exit a parse tree produced by stParser#stat.
    def exitStat(self, ctx:stParser.StatContext):
        pass


    # Enter a parse tree produced by stParser#functionStatement.
    def enterFunctionStatement(self, ctx:stParser.FunctionStatementContext):
        pass

    # Exit a parse tree produced by stParser#functionStatement.
    def exitFunctionStatement(self, ctx:stParser.FunctionStatementContext):
        pass


    # Enter a parse tree produced by stParser#labelStatment.
    def enterLabelStatment(self, ctx:stParser.LabelStatmentContext):
        pass

    # Exit a parse tree produced by stParser#labelStatment.
    def exitLabelStatment(self, ctx:stParser.LabelStatmentContext):
        pass


    # Enter a parse tree produced by stParser#forInitialCondition.
    def enterForInitialCondition(self, ctx:stParser.ForInitialConditionContext):
        pass

    # Exit a parse tree produced by stParser#forInitialCondition.
    def exitForInitialCondition(self, ctx:stParser.ForInitialConditionContext):
        pass


    # Enter a parse tree produced by stParser#forEndCondition.
    def enterForEndCondition(self, ctx:stParser.ForEndConditionContext):
        pass

    # Exit a parse tree produced by stParser#forEndCondition.
    def exitForEndCondition(self, ctx:stParser.ForEndConditionContext):
        pass


    # Enter a parse tree produced by stParser#forStepCondition.
    def enterForStepCondition(self, ctx:stParser.ForStepConditionContext):
        pass

    # Exit a parse tree produced by stParser#forStepCondition.
    def exitForStepCondition(self, ctx:stParser.ForStepConditionContext):
        pass


    # Enter a parse tree produced by stParser#forBlockStatements.
    def enterForBlockStatements(self, ctx:stParser.ForBlockStatementsContext):
        pass

    # Exit a parse tree produced by stParser#forBlockStatements.
    def exitForBlockStatements(self, ctx:stParser.ForBlockStatementsContext):
        pass


    # Enter a parse tree produced by stParser#ifCondition.
    def enterIfCondition(self, ctx:stParser.IfConditionContext):
        pass

    # Exit a parse tree produced by stParser#ifCondition.
    def exitIfCondition(self, ctx:stParser.IfConditionContext):
        pass


    # Enter a parse tree produced by stParser#ifBlockStatments.
    def enterIfBlockStatments(self, ctx:stParser.IfBlockStatmentsContext):
        pass

    # Exit a parse tree produced by stParser#ifBlockStatments.
    def exitIfBlockStatments(self, ctx:stParser.IfBlockStatmentsContext):
        pass


    # Enter a parse tree produced by stParser#switchBlock.
    def enterSwitchBlock(self, ctx:stParser.SwitchBlockContext):
        pass

    # Exit a parse tree produced by stParser#switchBlock.
    def exitSwitchBlock(self, ctx:stParser.SwitchBlockContext):
        pass


    # Enter a parse tree produced by stParser#switchLabel.
    def enterSwitchLabel(self, ctx:stParser.SwitchLabelContext):
        pass

    # Exit a parse tree produced by stParser#switchLabel.
    def exitSwitchLabel(self, ctx:stParser.SwitchLabelContext):
        pass


    # Enter a parse tree produced by stParser#switchLabelConstant.
    def enterSwitchLabelConstant(self, ctx:stParser.SwitchLabelConstantContext):
        pass

    # Exit a parse tree produced by stParser#switchLabelConstant.
    def exitSwitchLabelConstant(self, ctx:stParser.SwitchLabelConstantContext):
        pass


    # Enter a parse tree produced by stParser#switchBlockStatements.
    def enterSwitchBlockStatements(self, ctx:stParser.SwitchBlockStatementsContext):
        pass

    # Exit a parse tree produced by stParser#switchBlockStatements.
    def exitSwitchBlockStatements(self, ctx:stParser.SwitchBlockStatementsContext):
        pass


    # Enter a parse tree produced by stParser#defualtswitchBlockStatements.
    def enterDefualtswitchBlockStatements(self, ctx:stParser.DefualtswitchBlockStatementsContext):
        pass

    # Exit a parse tree produced by stParser#defualtswitchBlockStatements.
    def exitDefualtswitchBlockStatements(self, ctx:stParser.DefualtswitchBlockStatementsContext):
        pass


    # Enter a parse tree produced by stParser#assignmentStatement.
    def enterAssignmentStatement(self, ctx:stParser.AssignmentStatementContext):
        pass

    # Exit a parse tree produced by stParser#assignmentStatement.
    def exitAssignmentStatement(self, ctx:stParser.AssignmentStatementContext):
        pass


    # Enter a parse tree produced by stParser#leftHandAssignment.
    def enterLeftHandAssignment(self, ctx:stParser.LeftHandAssignmentContext):
        pass

    # Exit a parse tree produced by stParser#leftHandAssignment.
    def exitLeftHandAssignment(self, ctx:stParser.LeftHandAssignmentContext):
        pass


    # Enter a parse tree produced by stParser#rightHandAssignment.
    def enterRightHandAssignment(self, ctx:stParser.RightHandAssignmentContext):
        pass

    # Exit a parse tree produced by stParser#rightHandAssignment.
    def exitRightHandAssignment(self, ctx:stParser.RightHandAssignmentContext):
        pass


    # Enter a parse tree produced by stParser#expr.
    def enterExpr(self, ctx:stParser.ExprContext):
        pass

    # Exit a parse tree produced by stParser#expr.
    def exitExpr(self, ctx:stParser.ExprContext):
        pass


    # Enter a parse tree produced by stParser#functionParameterExpression.
    def enterFunctionParameterExpression(self, ctx:stParser.FunctionParameterExpressionContext):
        pass

    # Exit a parse tree produced by stParser#functionParameterExpression.
    def exitFunctionParameterExpression(self, ctx:stParser.FunctionParameterExpressionContext):
        pass


    # Enter a parse tree produced by stParser#constant.
    def enterConstant(self, ctx:stParser.ConstantContext):
        pass

    # Exit a parse tree produced by stParser#constant.
    def exitConstant(self, ctx:stParser.ConstantContext):
        pass


    # Enter a parse tree produced by stParser#expressionName.
    def enterExpressionName(self, ctx:stParser.ExpressionNameContext):
        pass

    # Exit a parse tree produced by stParser#expressionName.
    def exitExpressionName(self, ctx:stParser.ExpressionNameContext):
        pass


    # Enter a parse tree produced by stParser#ambiguousName.
    def enterAmbiguousName(self, ctx:stParser.AmbiguousNameContext):
        pass

    # Exit a parse tree produced by stParser#ambiguousName.
    def exitAmbiguousName(self, ctx:stParser.AmbiguousNameContext):
        pass


    # Enter a parse tree produced by stParser#identifierIndex.
    def enterIdentifierIndex(self, ctx:stParser.IdentifierIndexContext):
        pass

    # Exit a parse tree produced by stParser#identifierIndex.
    def exitIdentifierIndex(self, ctx:stParser.IdentifierIndexContext):
        pass


    # Enter a parse tree produced by stParser#identifierIndexValue.
    def enterIdentifierIndexValue(self, ctx:stParser.IdentifierIndexValueContext):
        pass

    # Exit a parse tree produced by stParser#identifierIndexValue.
    def exitIdentifierIndexValue(self, ctx:stParser.IdentifierIndexValueContext):
        pass



del stParser