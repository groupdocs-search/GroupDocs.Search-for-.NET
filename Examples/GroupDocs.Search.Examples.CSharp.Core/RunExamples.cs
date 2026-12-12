using GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch;
using GroupDocs.Search.Examples.CSharp.AdvancedUsage.CreatingAnIndex;
using GroupDocs.Search.Examples.CSharp.AdvancedUsage.Indexing;
using GroupDocs.Search.Examples.CSharp.AdvancedUsage.ManagingDictionaries;
using GroupDocs.Search.Examples.CSharp.AdvancedUsage.Scaling;
using GroupDocs.Search.Examples.CSharp.AdvancedUsage.Searching;
using GroupDocs.Search.Examples.CSharp.BasicUsage;
using GroupDocs.Search.Examples.CSharp.GettingStarted;
using GroupDocs.Search.Examples.CSharp.HighlightInHtml;
using System;

namespace GroupDocs.Search.Examples.CSharp
{
    class RunExamples
    {
        static void Main(string[] args)
        {
            Console.WriteLine("Open RunExamples.cs. \nIn the Main() method, uncomment the example that you want to run.");
            Console.WriteLine("=====================================================");

            //NOTE: Please uncomment the example you want to try out

            #region Getting Started ----------------------------------------------------------------------------------------------------

            SetLicenseFromFile.Run();
            //SetLicenseFromStream.Run();
            //SetMeteredLicense.Run();

            HelloWorld.Run();

            #endregion Getting Started ----------------------------------------------------------------------------------------------------

            #region Basic Usage ----------------------------------------------------------------------------------------------------

            //BuildYourFirstSearchSolution.RunSynchronousIndexing();
            //BuildYourFirstSearchSolution.RunAsynchronousIndexing();

            //BuildSearchQuery.Run();

            //WorkWithSearchResults.ObtainSearchResultInformation();
            //WorkWithSearchResults.HighlightSearchResults();

            //GetSupportedFileFormats.Run();

            #endregion Basic Usage ----------------------------------------------------------------------------------------------------

            #region Advanced Usage ----------------------------------------------------------------------------------------------------

            // Creating an Index ----------------------------------------------------------------------------------------------------

            //UsingEvents.OperationFinishedEvent();
            //UsingEvents.ErrorOccurredEvent();
            //UsingEvents.OperationProgressChangedEvent();
            //UsingEvents.OptimizationProgressChangedEvent();
            //UsingEvents.PasswordRequiredEvent();
            //UsingEvents.FileIndexingEvent();
            //UsingEvents.StatusChangedEvent();
            //UsingEvents.SearchPhaseCompletedEvent();
            //UsingEvents.ImagePreparingEvent();

            //UsingIndexRepository.Run();

            // Indexing ----------------------------------------------------------------------------------------------------

            //CharacterReplacementDuringIndexing.Run();

            //CharacterTypes.RegularCharacters();
            //CharacterTypes.BlendedCharacters();

            //CustomTextExtractors.Run();

            //CustomTextSegmenter.Run();

            //DeleteIndexedDocuments.Run();

            //DeleteIndexedPaths.Run();

            //DocumentAttributes.ChangeAttributes();
            //DocumentAttributes.AddAttributesDuringIndexing();

            //DocumentFilteringDuringIndexing.SettingAFilter();
            //DocumentFilteringDuringIndexing.CreationTimeFilters();
            //DocumentFilteringDuringIndexing.ModificationTimeFilters();
            //DocumentFilteringDuringIndexing.FilePathFilters();
            //DocumentFilteringDuringIndexing.FileLengthFilters();
            //DocumentFilteringDuringIndexing.FileExtensionFilter();
            //DocumentFilteringDuringIndexing.LogicalNotFilter();
            //DocumentFilteringDuringIndexing.LogicalAndFilter();
            //DocumentFilteringDuringIndexing.LogicalOrFilter();

            //DocumentRenaming.Run();

            //ExtractionInSeparateProcess.Run();

            //IndexingAdditionalFields.Run();

            //IndexingFromDifferentSources.IndexingFromFile();
            //IndexingFromDifferentSources.IndexingFromStream();
            //IndexingFromDifferentSources.IndexingFromStructure();
            //IndexingFromDifferentSources.IndexingFromUrl();
            //IndexingFromDifferentSources.IndexingFromFtp();
            //IndexingFromDifferentSources.IndexingFromAmazon();
            //IndexingFromDifferentSources.IndexingFromAzure();

            //IndexingMetadataOfDocuments.Run();

            //IndexingOptionsProperties.CancellationProperty();
            //IndexingOptionsProperties.IsAsyncProperty();
            //IndexingOptionsProperties.ThreadsProperty();
            //IndexingOptionsProperties.MetadataIndexingOptionsProperty();

            //IndexingPasswordProtectedDocuments.IndexingUsingThePasswordDictionary();
            //IndexingPasswordProtectedDocuments.IndexingUsingThePasswordRequiredEvent();

            //IndexingReports.Run();

            //IndexingWithStopWords.Run();

            //Logging.UseOfStandardFileLogger();
            //Logging.ImplementingCustomLogger();

            //MergeIndexes.Run();

            //OcrSupport.UseAsposeOcrConnector();
            //OcrSupport.UseTesseractOcrConnector();

            //OptimizeIndex.Run();

            //SeparateDataExtraction.Run();

            //StoringTextOfIndexedDocuments.Run();

            //TextFileEncodingDetection.SetEncoding();
            //TextFileEncodingDetection.ExternalEncodingDetection();

            //UpdateIndex.UpdateIndexedDocuments();
            //UpdateIndex.UpdateIndexVersion();

            // Searching ----------------------------------------------------------------------------------------------------

            //BooleanSearch.OperatorAnd();
            //BooleanSearch.OperatorOr();
            //BooleanSearch.OperatorNot();
            //BooleanSearch.ComplexQueries();

            //CaseSensitiveSearch.QueryInTextForm();
            //CaseSensitiveSearch.QueryInObjectForm();

            //DateRangeSearch.CreatingDateRangeSearchQueries();
            //DateRangeSearch.SpecifyingDateRangeSearchFormats();

            //DocumentFilteringInSearchResult.SettingAFilter();
            //DocumentFilteringInSearchResult.FilePathFilters();
            //DocumentFilteringInSearchResult.FileExtensionFilter();
            //DocumentFilteringInSearchResult.AttributeFilter();
            //DocumentFilteringInSearchResult.CombiningFilters();

            //FacetedSearch.SimpleFacetedSearch();
            //FacetedSearch.ComplexQuery();
            //FacetedSearch.UsingStandardFieldNames();

            //FuzzySearch.SettingFuzzySearchAlgorithm();
            //FuzzySearch.SettingStepFunction();

            //GettingIndexedDocuments.GettingDocuments();
            //GettingIndexedDocuments.GettingTextOfIndexedDocuments();

            //HighlightingSearchResults.HighlightingInEntireDocument();
            //HighlightingSearchResults.HighlightingInFragments();

            //HomophoneSearch.Run();

            //KeyboardLayoutCorrection.Run();

            //NumericRangeSearch.Run();

            //OutputAdapters.Run();

            //PhraseSearch.SimplePhraseSearch();
            //PhraseSearch.PhraseSearchWithWildcards();
            //PhraseSearch.PhraseSearchWithWildcards2();

            //QueriesInTextAndObjectForm.Run();

            //RegularExpressionSearch.Run();

            //ReverseImageSearch.Run();

            //SearchByChunks.Run();

            //SearchForDifferentWordForms.Run();

            //SearchForSpecialCharacters.Run();

            //SearchReports.Run();

            //SearchResults.Run();

            //SpellChecking.Run();

            //SynonymSearch.Run();

            //UsingAliases.Run();

            //WildcardSearch.QueryInTextForm();
            //WildcardSearch.QueryInObjectForm();

            // AI Search ----------------------------------------------------------------------------------------------------
            // The examples that use models are skipped until the model packages are prepared by the scripts
            // of the Models folder of the repository: see Models/README.md

            //AISearchQuickStart.Run();

            //RankedSearch.PerformingASearch();
            //RankedSearch.LimitingTheDocuments();
            //RankedSearch.ChannelsAndPassages();

            //ModelsForAISearch.LoadingAModelPackage();
            //ModelsForAISearch.ConfiguringTheOnnxRuntime();

            //EncodingDocuments.EncodingByTwoModels();
            //EncodingDocuments.ProgressAndCancellation();
            //EncodingDocuments.ChangingTheModel();

            //SearchByNeuralTerms.EncodingAndSearching();
            //SearchByNeuralTerms.SearchingWithoutTheModel();
            //SearchByNeuralTerms.WhyAPassageIsFound();

            //SearchByPassageVectors.WordVectorsModel();
            //SearchByPassageVectors.OpeningAnEncodedIndex();
            //SearchByPassageVectors.NeuralModelOfVectors();
            //SearchByPassageVectors.OneModelForSeveralIndexes();
            //SearchByPassageVectors.ModelOfYourApplication();

            //RerankingPassages.NeuralReranker();
            //RerankingPassages.SharedNeuralReranker();
            //RerankingPassages.RerankerOfYourApplication();

            //SemanticQueryExpansion.EnablingTheExpansion();
            //SemanticQueryExpansion.ExpansionOptions();

            //LanguageModels.ConnectingAService();
            //LanguageModels.ConfiguringTheClient();
            //LanguageModels.CountingRequestsAndTokens();
            //LanguageModels.AddressWithParameters();
            //LanguageModels.ImplementingTheInterface();

            //NaturalLanguageQueries.TranslatingAndRunningARequest();
            //NaturalLanguageQueries.TranslationOptions();

            //AnswersWithCitations.AskingAQuestion();
            //AnswersWithCitations.ShowingACitationInItsDocument();
            //AnswersWithCitations.AnsweringByPermittedDocuments();

            //DocumentCategories.SortingByTheIndexChannels();
            //DocumentCategories.SortingWithALanguageModel();
            //DocumentCategories.ReviewingTheDecisions();

            //SuggestingSynonyms.GettingTheSuggestions();
            //SuggestingSynonyms.WordsOfTheApplication();
            //SuggestingSynonyms.AddingTheAcceptedSynonyms();
            //SuggestingSynonyms.TakingMutualPairs();
            //SuggestingSynonyms.WorkingInParts();

            // Managing Dictionaries ----------------------------------------------------------------------------------------------------

            //AliasDictionary.Run();

            //Alphabet.Run();

            //CharacterReplacements.Run();

            //DocumentPasswords.Run();

            //HomophoneDictionary.Run();

            //SpellingCorrector.Run();

            //StopWordDictionary.Run();

            //SynonymDictionary.Run();

            //WordFormsProvider.Run();

            // Scaling ----------------------------------------------------------------------------------------------------

            //ConfiguringSearchNetwork.Run();

            //SearchNetworkDeployment.Run();

            //SearchNetworkNodeEvents.Run();

            //IndexingDocuments.Run();

            //DeletingDocuments.Run();

            //OptimizingShards.Run();

            //SynchronizingShards.Run();

            //WorkingWithAttributes.Run();

            //TextSearchInNetwork.Run();

            //ImageSearchInNetwork.Run();

            //HighlightingResultsInNetwork.Run();

            //GettingDocumentsInNetwork.Run();

            //GettingDocumentTextInNetwork.Run();

            //ManagingDictionariesInNetwork.Run();

            #endregion Advanced Usage ----------------------------------------------------------------------------------------------------

            #region Highlight Search Results in HTML ----------------------------------------------------------------------------------------------------

            //HighlightExample.Run();

            #endregion Highlight Search Results in HTML ----------------------------------------------------------------------------------------------------

            Console.WriteLine();
            Console.WriteLine("All done.");
            Console.ReadKey();
        }
    }
}
